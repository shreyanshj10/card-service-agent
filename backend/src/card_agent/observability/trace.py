"""One trace per customer turn: spans, tokens, cost, evidence and the final response."""

import json
import logging
import time
import uuid
from collections import Counter, deque
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)
_USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


class Trace:
    def __init__(self, **attributes: Any) -> None:
        self.id = f"tr_{uuid.uuid4().hex[:12]}"
        self.started_at = datetime.now(UTC)
        self._t0 = time.perf_counter()
        self.attributes: dict[str, Any] = attributes
        self.spans: list[dict[str, Any]] = []

    @contextmanager
    def span(self, name: str, kind: str, **attributes: Any) -> Iterator[dict[str, Any]]:
        """Time a step. An exception, or an "error" put in the yielded dict, marks it failed."""
        record: dict[str, Any] = {
            "name": name,
            "kind": kind,
            "start_ms": self._elapsed_ms(),
            "duration_ms": 0.0,
            "status": "ok",
            "attributes": attributes,
        }
        self.spans.append(record)
        try:
            yield attributes
        except Exception as error:
            attributes["error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            record["status"] = "error" if "error" in attributes else "ok"
            record["duration_ms"] = round(self._elapsed_ms() - record["start_ms"], 1)

    def export(self) -> dict[str, Any]:
        # A refused or truncated reply is a failed span but was still billed, so count it.
        billed = [s["attributes"] for s in self.spans if "usage" in s["attributes"]]
        return {
            "trace_id": self.id,
            "started_at": self.started_at.isoformat(timespec="milliseconds"),
            "duration_ms": self._elapsed_ms(),
            "models": list(dict.fromkeys(call["model"] for call in billed)),
            "usage": {key: sum(call["usage"][key] for call in billed) for key in _USAGE_KEYS},
            "cost_usd": round(sum(call["cost_usd"] for call in billed), 6),
            "errors": [
                {"span": s["name"], "error": s["attributes"]["error"]}
                for s in self.spans
                if s["status"] == "error"
            ],
            **self.attributes,
            "spans": self.spans,
        }

    def _elapsed_ms(self) -> float:
        return round((time.perf_counter() - self._t0) * 1000, 1)


class TraceStore:
    """Recent traces in memory for the UI; every trace appended to a daily JSONL file."""

    # ponytail: single process. Export to OpenTelemetry once there is more than one replica.
    def __init__(self, directory: Path | None, keep: int = 500) -> None:
        self._recent: deque[dict[str, Any]] = deque(maxlen=keep)
        self._directory = directory

    def save(self, trace: dict[str, Any]) -> None:
        self._recent.append(trace)
        if self._directory is None:
            return
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            path = self._directory / f"{trace['started_at'][:10]}.jsonl"
            with path.open("a", encoding="utf-8") as file:
                file.write(json.dumps(trace, ensure_ascii=False, default=str) + "\n")
        except OSError:  # Losing a trace must not lose the customer's answer.
            log.exception("Could not write trace %s", trace["trace_id"])

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        return list(self._recent)[-limit:][::-1]

    def get(self, trace_id: str) -> dict[str, Any] | None:
        return next((t for t in self._recent if t["trace_id"] == trace_id), None)

    def metrics(self) -> dict[str, Any]:
        traces = list(self._recent)
        turns = len(traces)
        durations = sorted(t["duration_ms"] for t in traces)
        conversations = len({t["conversation_id"] for t in traces})
        cost = sum(t["cost_usd"] for t in traces)
        cache_read = sum(t["usage"]["cache_read_tokens"] for t in traces)
        prompt = cache_read + sum(
            t["usage"]["input_tokens"] + t["usage"]["cache_write_tokens"] for t in traces
        )
        return {
            "turns": turns,
            "conversations": conversations,
            "latency_p50_ms": _percentile(durations, 0.50),
            "latency_p95_ms": _percentile(durations, 0.95),
            "cost_usd": round(cost, 6),
            "cost_per_turn_usd": round(cost / turns, 6) if turns else 0,
            "cost_per_conversation_usd": round(cost / conversations, 6) if turns else 0,
            "prompt_tokens": prompt,
            "output_tokens": sum(t["usage"]["output_tokens"] for t in traces),
            "cache_read_share": round(cache_read / prompt, 4) if prompt else 0,
            "turns_with_errors": sum(1 for t in traces if t["errors"]),
            "turns_degraded": sum(1 for t in traces if t["response"]["degraded"]),
            "outcomes": dict(Counter(str(t["response"]["outcome"]) for t in traces)),
        }


def _percentile(ordered: list[float], q: float) -> float:
    return ordered[min(int(q * len(ordered)), len(ordered) - 1)] if ordered else 0
