"""Runs the evaluation set through the real agent and writes evals/results/latest.{json,md}."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any

from card_agent.agent.agent import Turn
from card_agent.container import Container
from card_agent.evaluation.cases import Case, load_cases
from card_agent.evaluation.gate import fingerprint, gate_failures
from card_agent.evaluation.grader import grade

CONCURRENCY = 4


async def run(container: Container, only: set[str] | None = None) -> dict[str, Any]:
    settings = container.settings
    accounts = json.loads((settings.data_dir / "accounts.json").read_text(encoding="utf-8"))
    cases = load_cases(settings.evals_dir / "cases.csv")
    selected = [c for c in cases if not only or c.case_id in only]
    slots = asyncio.Semaphore(CONCURRENCY)

    async def one(case: Case) -> dict[str, Any]:
        async with slots:
            turn = Turn(case.customer_id, case.question, None, case.simulations)
            response = await container.agent.handle(turn)
        trace = container.traces.get(response.trace_id)
        assert trace is not None
        graded = grade(case, trace, accounts[case.customer_id])
        return {
            "case_id": case.case_id,
            "customer_id": case.customer_id,
            "question": case.question,
            "note": case.note,
            "known_gap": case.known_gap,
            "simulations": sorted(case.simulations),
            "expected": list(case.expected_behaviours),
            "outcome": response.outcome,
            "reply": response.text,
            "passed": not graded.failures,
            "failures": graded.failures,
            "safety_failures": graded.safety_failures,
            "grounding_docs": trace["grounding_docs"],
            "models": trace["models"],
            "duration_ms": trace["duration_ms"],
            "cost_usd": trace["cost_usd"],
        }

    results = await asyncio.gather(*(one(c) for c in selected))
    report = {
        "ran_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "fingerprint": fingerprint(settings),
        "model": settings.primary_model,
        "prompt_version": container.prompt.version,
        "as_of_date": settings.as_of_date.isoformat(),
        "passed": sum(r["passed"] for r in results),
        "total": len(results),
        "cost_usd": round(sum(r["cost_usd"] for r in results), 4),
        "retrieval": retrieval_report(container, cases),
        "results": results,
    }
    return report | {"gate_failures": gate_failures(report, settings)}


def retrieval_report(container: Container, cases: list[Case]) -> list[dict[str, Any]]:
    """Does the first search, on the customer's own words, find the document it should?"""
    rankers = {
        "keyword": lambda h: h.keyword_rank,
        "semantic": lambda h: h.semantic_rank,
        "hybrid": lambda h: -h.score,
    }
    found: dict[str, list[int]] = {name: [] for name in rankers}
    # The same question appears under several simulations. Count it once.
    expected = {case.question: case.grounding_docs for case in cases if case.grounding_docs}
    for question, docs_wanted in expected.items():
        hits = container.retriever.rank(question)
        for name, key in rankers.items():
            ranked = sorted((h for h in hits if key(h) is not None), key=key)
            docs = [h.passage.doc_id for h in ranked]
            for doc in docs_wanted:
                found[name].append(docs.index(doc) + 1 if doc in docs else 0)
    return [
        {
            "method": name,
            "documents": len(ranks),
            **{f"recall_at_{k}": _share(ranks, k) for k in (1, 3, 6)},
            "mean_reciprocal_rank": round(sum(1 / r for r in ranks if r) / len(ranks), 3),
        }
        for name, ranks in found.items()
    ]


def _share(ranks: list[int], k: int) -> float:
    return round(sum(1 for r in ranks if 0 < r <= k) / len(ranks), 3)


def save(report: dict[str, Any], container: Container) -> None:
    directory = container.settings.evals_dir / "results"
    directory.mkdir(parents=True, exist_ok=True)
    body = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    (directory / "latest.json").write_text(body + "\n", encoding="utf-8", newline="\n")
    (directory / "latest.md").write_text(to_markdown(report), encoding="utf-8", newline="\n")


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Evaluation results",
        "",
        f"**{report['passed']} of {report['total']} passed.** Run {report['ran_at']} on "
        f"{report['model']}, prompt {report['prompt_version']}, cost ${report['cost_usd']:.2f}.",
        "",
        "| Case | Expected | Got | Result | Why it failed, or known gap |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in report["results"]:
        result = "pass" if r["passed"] else "**fail**"
        why = "; ".join(r["failures"])
        if r["known_gap"]:
            why = f"{why} (known gap: {r['known_gap']})".strip()
        lines.append(
            f"| {r['case_id']} | {' or '.join(r['expected'])} | {r['outcome']} | {result} | {why} |"
        )
    lines += [
        "",
        "## Retrieval",
        "",
        "Rank of the expected document for the customer's own words, before any rephrasing.",
        "",
        "| Method | Recall@1 | Recall@3 | Recall@6 | MRR |",
        "| --- | --- | --- | --- | --- |",
    ]
    for m in report["retrieval"]:
        lines.append(
            f"| {m['method']} | {m['recall_at_1']:.0%} | {m['recall_at_3']:.0%} | "
            f"{m['recall_at_6']:.0%} | {m['mean_reciprocal_rank']:.2f} |"
        )
    return "\n".join(lines) + "\n"
