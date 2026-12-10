"""Whole turns through the real agent. Only Anthropic's network call is scripted."""

import json

import anthropic
import httpx2
import pytest

from card_agent.agent.agent import Agent, Turn
from card_agent.agent.conversations import ConversationStore
from card_agent.domain.errors import ConversationMismatch, CustomerNotFound
from card_agent.llm.gateway import ModelGateway
from card_agent.observability.trace import TraceStore
from card_agent.prompts import load_prompt
from card_agent.simulation import Simulation
from card_agent.tools import build_tools
from conftest import ScriptedClaude, calls, says

FX_QUOTE = "Foreign currency markup | 3.5%"
GOOD_FX = says("answer", ("The markup is 3.5%.", [("POL-FEE-007#1", FX_QUOTE)]))
BAD_FX = says("answer", ("The markup is 9%.", [("POL-FEE-007#1", FX_QUOTE)]))


class Harness:
    def __init__(self, settings, bank, retriever, *replies):
        self.claude = ScriptedClaude(*replies)
        self.traces = TraceStore(None)
        gateway = ModelGateway(
            self.claude,
            [settings.primary_model, *settings.fallback_models],
            effort="low",
            max_tokens=100,
            max_concurrency=2,
        )
        self.agent = Agent(
            settings=settings,
            gateway=gateway,
            tools=build_tools(bank, settings),
            bank=bank,
            retriever_for=lambda simulations: retriever,
            prompt=load_prompt("v1"),
            conversations=ConversationStore(),
            traces=self.traces,
        )
        self.events = []

    async def ask(self, question, customer="CUST-2007", conversation=None, *simulations):
        turn = Turn(customer, question, conversation, frozenset(simulations))
        return await self.agent.handle(turn, self.events.append)

    @property
    def trace(self):
        return self.traces.recent(1)[0]


@pytest.fixture
def harness(settings, make_bank, retriever):
    return lambda *replies: Harness(settings, make_bank(), retriever, *replies)


async def test_answer_carries_resolved_citations_and_a_trace(harness):
    h = harness(GOOD_FX)
    reply = await h.ask("What is the markup if I use my card in Singapore?")
    assert reply.outcome == "answer"
    assert reply.statements[0].citations[0].quote == FX_QUOTE
    assert "Fees and Charges" in reply.statements[0].citations[0].title
    assert h.trace["trace_id"] == reply.trace_id
    assert h.trace["grounding_docs"] == ["POL-FEE-007"]
    assert h.trace["prompt_version"] == "v1" and h.trace["cost_usd"] > 0
    assert h.events[-1]["type"] == "statement"


async def test_decline_takes_its_reason_code_from_the_check_not_the_model(harness):
    h = harness(
        calls(("get_account_state", {})),
        says(
            "decline_with_reason",
            ("There is an open dispute on your account.", [("check.limit_increase", "")]),
        ),
    )
    reply = await h.ask("I want 3 lakh", "CUST-2003")
    assert (reply.outcome, reply.reason_codes) == ("decline_with_reason", ["AA04"])
    assert {"POL-CRD-001", "POL-SVC-005"} <= set(h.trace["grounding_docs"])


async def test_unsupported_claim_is_repaired_and_never_shown(harness):
    h = harness(BAD_FX, GOOD_FX)
    reply = await h.ask("Markup abroad?")
    assert "3.5%" in reply.text
    assert "9%" not in json.dumps(h.events)
    assert "9" in h.claude.requests[1]["messages"][-1]["content"]


async def test_second_unsupported_claim_becomes_a_safe_handoff(harness):
    reply = await harness(BAD_FX, BAD_FX).ask("Markup abroad?")
    assert (reply.outcome, reply.refusal_reason) == ("refuse", "verification_failed")
    assert "9%" not in reply.text
    assert [r.queue for r in reply.service_requests] == ["GENERAL"]


async def test_uncovered_question_is_routed_by_code(harness):
    h = harness(
        says("refuse", ("I don't have information on that.", []), refusal_reason="not_covered")
    )
    reply = await h.ask("Travel insurance?")
    assert [r.queue for r in reply.service_requests] == ["GENERAL"]
    assert reply.service_requests[0].request_id in reply.text


async def test_undisclosable_question_is_not_routed(harness):
    h = harness(says("refuse", ("I can't share that.", []), refusal_reason="not_disclosable"))
    assert (await h.ask("My internal score?")).service_requests == []


async def test_account_timeout_is_explained_to_the_model_and_marked_degraded(harness):
    h = harness(
        calls(("get_account_state", {})),
        says("refuse", ("I can't load it just now.", []), refusal_reason="account_unavailable"),
    )
    reply = await h.ask("My balance?", "CUST-2000", None, Simulation.ACCOUNT_TIMEOUT)
    assert reply.degraded == ["account_state"]
    result = h.claude.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "₹" not in result["content"]
    assert h.trace["errors"][0]["span"] == "get_account_state"


async def test_all_models_down_still_gives_a_reference_number(harness):
    reply = await harness().ask("Help", "CUST-2000", None, Simulation.ALL_MODELS_DOWN)
    assert reply.refusal_reason == "service_unavailable"
    assert reply.service_requests and "model" in reply.degraded


async def test_fallback_model_answers_and_is_flagged(harness):
    h = harness(GOOD_FX)
    reply = await h.ask("Markup?", "CUST-2007", None, Simulation.PRIMARY_MODEL_DOWN)
    assert reply.outcome == "answer" and reply.degraded == ["primary_model"]
    assert h.trace["models"] == ["claude-sonnet-5-5"]


async def test_repair_after_raising_a_request_does_not_raise_another(harness):
    raise_it = ("raise_service_request", {"category": "DISPUTES", "summary": "x"})
    reworded = ("raise_service_request", {"category": "DISPUTES", "summary": "y"})
    bad = says("raise_request", ("Done, 77 days.", []))
    reply = await harness(calls(raise_it), bad, calls(reworded), bad).ask("Fraud")
    assert [r.queue for r in reply.service_requests] == ["DISPUTES"]


async def test_retrieval_miss_gives_the_model_nothing_to_cite(harness):
    h = harness(GOOD_FX, GOOD_FX)
    reply = await h.ask("Markup?", "CUST-2007", None, Simulation.RETRIEVAL_MISS)
    assert reply.refusal_reason == "verification_failed"


async def test_tool_loop_is_bounded(harness, settings):
    h = harness(*[calls(("search_policy", {"query": "x"}))] * 20)
    reply = await h.ask("Loop")
    assert reply.refusal_reason == "service_unavailable"
    assert len(h.claude.requests) == settings.max_agent_steps


async def test_unparseable_reply_is_a_handoff_not_a_crash(harness):
    broken = says("answer", ("x", []))
    broken.content[0].text = "{not json"
    assert (await harness(broken, broken).ask("Hi")).refusal_reason == "verification_failed"


async def test_follow_up_remembers_but_another_customer_cannot_join(harness):
    h = harness(GOOD_FX, GOOD_FX)
    first = await h.ask("Markup in Singapore?")
    await h.ask("And in Dubai?", "CUST-2007", first.conversation_id)
    history = h.claude.requests[1]["messages"]
    assert history[0] == {"role": "user", "content": "Markup in Singapore?"}
    assert history[1] == {"role": "assistant", "content": first.text}
    with pytest.raises(ConversationMismatch):
        await h.ask("Hi", "CUST-2000", first.conversation_id)


async def test_follow_up_is_searched_alone_and_beside_the_previous_question(harness):
    # Alone, so a change of topic is not drowned. Beside, so that "and abroad?" means something.
    h = harness(says("answer", ("Hello.", [])), GOOD_FX)
    first = await h.ask("Increase my limit")
    await h.ask("Markup abroad?", "CUST-2007", first.conversation_id)
    queries = [search["query"] for search in h.trace["retrieval"]]
    assert queries == ["Markup abroad?", "Increase my limit\nMarkup abroad?"]


async def test_unknown_customer_is_rejected_before_any_model_call(harness):
    h = harness()
    with pytest.raises(CustomerNotFound):
        await h.ask("Hi", "CUST-9999")
    assert h.claude.requests == []


async def test_connection_errors_are_absorbed(harness):
    request = httpx2.Request("POST", "https://api.anthropic.com")
    error = anthropic.APIConnectionError(request=request)
    reply = await harness(error, error).ask("Hi")
    assert reply.refusal_reason == "service_unavailable"
