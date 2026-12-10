"""The only module that talks to Anthropic: fallback chain, circuit breaker, usage and cost."""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Any

import anthropic

from card_agent.domain.errors import ModelsUnavailable
from card_agent.observability.trace import Trace

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Price:
    """USD per million tokens."""

    input: float
    output: float
    cache_read: float
    cache_write: float


PRICES = {
    "claude-opus-5-5": Price(4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-5": Price(2.00, 10.00, 0.10, 2.50),
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01, 0.125),
}

# Worth trying another model. A malformed request or a bad key would fail there too, so those
# are not in this list.
_TRY_NEXT_MODEL = (
    anthropic.APIConnectionError,  # includes timeouts
    anthropic.RateLimitError,
    anthropic.InternalServerError,  # every 5xx, including 529 overloaded
    anthropic.NotFoundError,  # model retired, or not enabled for this workspace
)


class UnusableReply(Exception):
    """The model answered, but declined or ran out of output tokens."""


class ModelGateway:
    COOL_DOWN_S = 30.0

    def __init__(
        self,
        client: Any,
        models: list[str],
        *,
        effort: str,
        max_tokens: int,
        max_concurrency: int,
        enabled: bool = True,
    ) -> None:
        if unpriced := [m for m in models if m not in PRICES]:
            raise ValueError(f"Add a price for {unpriced} to PRICES so cost can be reported")
        self._client = client
        self.models = models
        self._enabled = enabled
        self._effort = effort
        self._max_tokens = max_tokens
        self._slots = asyncio.Semaphore(max_concurrency)
        self._down_until: dict[str, float] = {}

    async def complete(
        self,
        trace: Trace,
        *,
        system: str,
        messages: list[dict],
        tools: list[dict],
        schema: dict,
        simulate_down: frozenset[str] = frozenset(),
    ) -> Any:
        """Return the first usable reply from the chain, or raise ModelsUnavailable."""
        if not self._enabled:
            raise ModelsUnavailable("no API key is configured")
        for model in self._candidates():
            try:
                with trace.span(model, "model", model=model) as attributes:
                    if model in simulate_down:
                        raise UnusableReply("simulated outage")
                    async with self._slots:
                        reply = await self._client.messages.create(
                            model=model,
                            max_tokens=self._max_tokens,
                            # Tools and system prompt are the same for every request, so this
                            # cached prefix is shared by all customers.
                            system=[
                                {
                                    "type": "text",
                                    "text": system,
                                    "cache_control": {"type": "ephemeral"},
                                }
                            ],
                            messages=messages,
                            tools=tools,
                            output_config={
                                "effort": self._effort,
                                "format": {"type": "json_schema", "schema": schema},
                            },
                        )
                    attributes |= {
                        "usage": _usage(reply.usage),
                        "cost_usd": _cost(model, reply.usage),
                        "stop_reason": reply.stop_reason,
                        "request_id": getattr(reply, "_request_id", None),
                    }
                    if reply.stop_reason not in ("end_turn", "tool_use"):
                        raise UnusableReply(f"stop_reason={reply.stop_reason}")
                    return reply
            except UnusableReply as error:
                log.warning("%s gave no usable reply: %s", model, error)
            except _TRY_NEXT_MODEL as error:
                log.warning("%s unavailable: %s", model, type(error).__name__)
                self._down_until[model] = time.monotonic() + self.COOL_DOWN_S
            except anthropic.AnthropicError as error:
                log.error("Request rejected, not trying other models: %s", error)
                raise ModelsUnavailable(type(error).__name__) from error
        raise ModelsUnavailable("every model in the chain failed")

    def _candidates(self) -> list[str]:
        """Skip models that failed moments ago, unless that leaves nothing to try."""
        now = time.monotonic()
        healthy = [m for m in self.models if self._down_until.get(m, 0) <= now]
        return healthy or self.models


def _usage(usage: Any) -> dict[str, int]:
    return {
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_read_tokens": usage.cache_read_input_tokens or 0,
        "cache_write_tokens": usage.cache_creation_input_tokens or 0,
    }


def _cost(model: str, usage: Any) -> float:
    price, tokens = PRICES[model], _usage(usage)
    return (
        tokens["input_tokens"] * price.input
        + tokens["output_tokens"] * price.output
        + tokens["cache_read_tokens"] * price.cache_read
        + tokens["cache_write_tokens"] * price.cache_write
    ) / 1_000_000
