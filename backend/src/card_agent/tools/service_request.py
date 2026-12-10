"""raise_service_request: hand something to the team that owns it."""

import asyncio
from typing import Any

from card_agent.domain.errors import InvalidCategory
from card_agent.domain.models import Evidence, ServiceRequest
from card_agent.integrations.bank import BankTools
from card_agent.tools.base import Tool, ToolResult, TurnContext

ROUTING_POLICY = "POL-SVC-006"


class RaiseServiceRequest(Tool):
    name = "raise_service_request"

    def __init__(self, bank: BankTools) -> None:
        self._bank = bank
        routes = "; ".join(f"{q.name}: {q.intent} ({q.sla_text})" for q in bank.queues.values())
        self.description = (
            "Create a service request for the signed-in customer so that a colleague acts on it. "
            f"Queues: {routes}."
        )
        self.input_schema: dict[str, Any] = {
            "category": {"type": "string", "enum": list(bank.queues)},
            "summary": {
                "type": "string",
                "description": "One or two sentences for the colleague, using only what the "
                "customer said.",
            },
        }

    async def run(self, ctx: TurnContext, arguments: dict[str, Any]) -> ToolResult:
        category = arguments["category"]
        # ponytail: one request per queue per turn, so a repaired draft cannot raise duplicates.
        # Two disputes in one message share a ticket; use an idempotency key to split them.
        if existing := next((r for r in ctx.requests if r.queue == category), None):
            return ToolResult([self._evidence(existing)], "Already raised in this turn.")
        try:
            raw = await asyncio.to_thread(
                self._bank.raise_service_request, ctx.customer_id, category, arguments["summary"]
            )
        except InvalidCategory:
            return ToolResult(
                message=f"{category} is not a valid queue. Use one of "
                f"{', '.join(self._bank.queues)}, or GENERAL if none clearly fits.",
                is_error=True,
            )
        request = ServiceRequest(**raw, sla_text=self._bank.queues[raw["queue"]].sla_text)
        ctx.requests.append(request)
        return ToolResult([self._evidence(request)])

    def _evidence(self, request: ServiceRequest) -> Evidence:
        return Evidence(
            f"request.{request.request_id}",
            "request",
            f"Service request {request.request_id}",
            f"Request {request.request_id} raised to the {request.queue} queue. "
            f"Service level: {request.sla_text}.",
            policy_refs=(ROUTING_POLICY,),
        )
