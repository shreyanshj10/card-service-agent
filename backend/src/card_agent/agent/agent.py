"""One customer turn, from question to verified answer.

retrieve -> [ model <-> tools ] -> verify -> respond
                 ^                   |
                 +---- one repair ---+        anything else -> safe handoff to a person
"""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from card_agent.agent.conversations import ConversationStore
from card_agent.agent.verifier import verify
from card_agent.domain.errors import CustomerNotFound, ModelsUnavailable
from card_agent.domain.models import (
    AgentResponse,
    Citation,
    Draft,
    DraftStatement,
    Evidence,
    Outcome,
    RefusalReason,
    Statement,
)
from card_agent.integrations.bank import BankTools
from card_agent.knowledge.retriever import HybridRetriever
from card_agent.llm.gateway import ModelGateway
from card_agent.observability.trace import Trace, TraceStore
from card_agent.prompts import Prompt
from card_agent.settings import Settings
from card_agent.simulation import Simulation
from card_agent.tools import Tool, ToolResult, TurnContext

log = logging.getLogger(__name__)
Emit = Callable[[dict[str, Any]], None]

_HANDOFF_TEXT = {
    RefusalReason.VERIFICATION_FAILED: (
        "I could not confirm an answer to that from our policies, and I would rather not guess."
    ),
    RefusalReason.SERVICE_UNAVAILABLE: (
        "I am having trouble answering right now, and I would rather not guess."
    ),
}


@dataclass(frozen=True)
class Turn:
    customer_id: str
    message: str
    conversation_id: str | None = None
    simulations: frozenset[Simulation] = frozenset()


class Agent:
    def __init__(
        self,
        *,
        settings: Settings,
        gateway: ModelGateway,
        tools: list[Tool],
        bank: BankTools,
        retriever_for: Callable[[frozenset[Simulation]], HybridRetriever],
        prompt: Prompt,
        conversations: ConversationStore,
        traces: TraceStore,
    ) -> None:
        self._settings = settings
        self._gateway = gateway
        self._tools = {tool.name: tool for tool in tools}
        self._tool_definitions = [tool.definition() for tool in tools]
        self._bank = bank
        self._retriever_for = retriever_for
        self._prompt = prompt
        self._conversations = conversations
        self._traces = traces
        self._schema = Draft.model_json_schema()

    async def handle(self, turn: Turn, emit: Emit = lambda event: None) -> AgentResponse:
        if not self._bank.has_customer(turn.customer_id):
            raise CustomerNotFound(turn.customer_id)
        conversation_id, history = self._conversations.open(turn.conversation_id, turn.customer_id)
        ctx = TurnContext(
            turn.customer_id,
            self._settings.as_of_date,
            self._retriever_for(turn.simulations),
            turn.simulations,
        )
        trace = Trace(
            conversation_id=conversation_id,
            customer_id=turn.customer_id,
            question=turn.message,
            prompt_version=self._prompt.version,
            prompt_sha=self._prompt.sha,
            as_of=self._settings.as_of_date.isoformat(),
            simulations=sorted(turn.simulations),
            retrieval_mode=ctx.retriever.mode,
        )

        draft: Draft | None = None
        failure: RefusalReason | None = None
        try:
            async with asyncio.timeout(self._settings.turn_timeout_s):
                draft = await self._compose(turn, ctx, trace, history, emit)
            if draft is None:
                failure = RefusalReason.VERIFICATION_FAILED
        except (ModelsUnavailable, TimeoutError) as error:
            log.warning("Turn %s could not be answered: %s", trace.id, error)
            failure = RefusalReason.SERVICE_UNAVAILABLE
            ctx.degraded.append("model")

        if draft and any(s["kind"] == "model" and s["status"] == "error" for s in trace.spans):
            ctx.degraded.append("primary_model")
        statements = (
            [self._resolve(s, ctx) for s in draft.statements]
            if draft
            else [Statement(text=_HANDOFF_TEXT[failure], kind="conversational")]
        )
        refusal = failure or (
            RefusalReason(draft.refusal_reason) if draft and draft.refusal_reason else None
        )
        if failure or refusal is RefusalReason.NOT_COVERED:
            statements.append(await self._route_to_person(turn, ctx, trace))

        response = AgentResponse(
            conversation_id=conversation_id,
            trace_id=trace.id,
            outcome=draft.outcome if draft else Outcome.REFUSE,
            refusal_reason=refusal,
            statements=statements,
            reason_codes=self._reason_codes(draft, ctx),
            service_requests=ctx.requests,
            degraded=list(dict.fromkeys(ctx.degraded)),
        )
        self._conversations.append(conversation_id, turn.customer_id, turn.message, response.text)
        self._record(trace, ctx, response)
        for statement in response.statements:
            emit({"type": "statement", "statement": statement.model_dump(mode="json")})
        return response

    # ------------------------------------------------------------ model loop

    async def _compose(
        self, turn: Turn, ctx: TurnContext, trace: Trace, history: list[dict], emit: Emit
    ) -> Draft | None:
        """Return a verified draft, or None if the model could not produce one."""
        ctx.ledger.add(
            Evidence("customer.message", "customer", "What the customer said", turn.message)
        )
        # Search the message alone, so that a change of topic is not drowned by the last question.
        # Then search it beside the last question, so that "and abroad?" means something.
        queries = [turn.message]
        if previous := next((m["content"] for m in reversed(history) if m["role"] == "user"), None):
            queries.append(f"{previous}\n{turn.message}")
        for query in queries:
            await self._run_tool("search_policy", {"query": query}, ctx, trace, emit)
        messages = [*history, {"role": "user", "content": self._opening(turn, ctx)}]

        repairs_left = self._settings.max_repairs
        for _ in range(self._settings.max_agent_steps):
            emit({"type": "stage", "stage": "thinking"})
            reply = await self._gateway.complete(
                trace,
                system=self._prompt.text,
                messages=messages,
                tools=self._tool_definitions,
                schema=self._schema,
                simulate_down=self._models_down(turn.simulations),
            )
            messages.append({"role": "assistant", "content": reply.content})
            if reply.stop_reason == "tool_use":
                messages.append(
                    {"role": "user", "content": await self._call_tools(reply, ctx, trace, emit)}
                )
                continue

            emit({"type": "stage", "stage": "verifying"})
            draft, problems = self._check(reply, ctx, trace)
            if not problems:
                return draft
            if repairs_left == 0:
                return None
            repairs_left -= 1
            ctx.repairing = True
            messages.append({"role": "user", "content": _repair_request(problems)})
        raise ModelsUnavailable("the model did not finish within the step limit")

    @staticmethod
    def _opening(turn: Turn, ctx: TurnContext) -> str:
        # JSON keeps customer text and policy text inside quoted values, so neither can pose as
        # the structure of the prompt.
        return json.dumps(
            {
                "as_of_date": ctx.as_of.isoformat(),
                "policy_evidence": _render(ToolResult(ctx.ledger.of_kind("policy"))),
                "customer_message": turn.message,
            },
            ensure_ascii=False,
        )

    async def _call_tools(
        self, reply: Any, ctx: TurnContext, trace: Trace, emit: Emit
    ) -> list[dict]:
        blocks = [b for b in reply.content if b.type == "tool_use"]
        results = await asyncio.gather(
            *(self._run_tool(b.name, b.input, ctx, trace, emit) for b in blocks)
        )
        return [
            {
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": json.dumps(_render(result), ensure_ascii=False),
                "is_error": result.is_error,
            }
            for block, result in zip(blocks, results, strict=True)
        ]

    async def _run_tool(
        self, name: str, arguments: dict, ctx: TurnContext, trace: Trace, emit: Emit
    ) -> ToolResult:
        emit({"type": "stage", "stage": name})
        with trace.span(name, "tool", arguments=arguments) as attributes:
            result = await self._tools[name].run(ctx, arguments)
            attributes["evidence"] = [e.id for e in result.evidence]
            if result.is_error:
                attributes["error"] = result.message.split(". ")[0]
        ctx.ledger.add(*result.evidence)
        return result

    @staticmethod
    def _check(reply: Any, ctx: TurnContext, trace: Trace) -> tuple[Draft | None, list[str]]:
        with trace.span("verify_citations", "verify") as attributes:
            text = next((b.text for b in reply.content if b.type == "text"), "")
            try:
                draft = Draft.model_validate_json(text)
                problems = verify(draft, ctx)
            except ValidationError:
                draft, problems = None, ["The reply did not match the required JSON schema."]
            attributes["problems"] = problems
            if problems:
                attributes["error"] = f"{len(problems)} unsupported claim(s) blocked"
        return draft, problems

    def _models_down(self, simulations: frozenset[Simulation]) -> frozenset[str]:
        if Simulation.ALL_MODELS_DOWN in simulations:
            return frozenset(self._gateway.models)
        if Simulation.PRIMARY_MODEL_DOWN in simulations:
            return frozenset(self._gateway.models[:1])
        return frozenset()

    # ------------------------------------------------------------ response

    async def _route_to_person(self, turn: Turn, ctx: TurnContext, trace: Trace) -> Statement:
        if not ctx.requests:
            summary = f"The assistant could not answer this question: {turn.message[:300]}"
            arguments = {"category": "GENERAL", "summary": summary}
            await self._run_tool("raise_service_request", arguments, ctx, trace, lambda event: None)
        request = ctx.requests[0]
        evidence = ctx.ledger.get(f"request.{request.request_id}")
        return Statement(
            text=f"I have passed this to a colleague, who will look at it within "
            f"{request.sla_text}. Your reference is {request.request_id}.",
            kind="factual",
            citations=[_cite(evidence)],
        )

    @staticmethod
    def _resolve(draft: DraftStatement, ctx: TurnContext) -> Statement:
        citations = []
        for c in draft.citations:
            if evidence := ctx.ledger.get(c.source_id):
                citations.append(_cite(evidence, c.quote))
        return Statement(text=draft.text, kind=draft.kind, citations=citations)

    @staticmethod
    def _reason_codes(draft: Draft | None, ctx: TurnContext) -> list[str]:
        if draft is None or draft.outcome is not Outcome.DECLINE:
            return []
        cited = [ctx.ledger.get(c.source_id) for s in draft.statements for c in s.citations]
        codes = [code for e in cited if e and e.decision == "decline" for code in e.reason_codes]
        return list(dict.fromkeys(codes))

    def _record(self, trace: Trace, ctx: TurnContext, response: AgentResponse) -> None:
        cited_ids = dict.fromkeys(c.source_id for s in response.statements for c in s.citations)
        cited = [e for i in cited_ids if (e := ctx.ledger.get(i))]
        trace.attributes |= {
            "grounding_docs": sorted({doc for e in cited for doc in e.policy_refs}),
            "retrieval": [
                {
                    "query": query,
                    "hits": [_hit(h) for h in result.hits],
                    "withheld": [_hit(h) for h in result.withheld],
                }
                for query, result in ctx.searches
            ],
            "checks": [
                {"id": e.id, "decision": e.decision, "policy_refs": e.policy_refs}
                for e in ctx.ledger.of_kind("check")
            ],
            "staff_notes": ctx.staff_notes,
            "response": response.model_dump(mode="json"),
        }
        self._traces.save(trace.export())


def _render(result: ToolResult) -> dict[str, Any]:
    items = []
    for e in result.evidence:
        item = {"id": e.id, "text": e.text}
        if e.kind == "policy":
            item["title"] = e.title
        if e.decision:
            item["decision"] = e.decision
        items.append(item)
    return {"evidence": items} | ({"message": result.message} if result.message else {})


def _repair_request(problems: list[str]) -> str:
    return (
        "Your reply was not sent to the customer because it failed these checks:\n- "
        + "\n- ".join(problems)
        + "\nReply again in full, using only evidence you were given. If the evidence does not "
        "support an answer, refuse."
    )


def _cite(evidence: Evidence, quote: str = "") -> Citation:
    return Citation(
        source_id=evidence.id,
        kind=evidence.kind,
        title=evidence.title,
        quote=quote if evidence.kind == "policy" else evidence.text,
    )


def _hit(hit: Any) -> dict[str, Any]:
    return {
        "passage_id": hit.passage.id,
        "title": hit.passage.title,
        "score": round(hit.score, 4),
        "keyword_rank": hit.keyword_rank,
        "semantic_rank": hit.semantic_rank,
        "status": hit.passage.status,
        "status_reason": hit.passage.status_reason,
        "text": hit.passage.text,
    }
