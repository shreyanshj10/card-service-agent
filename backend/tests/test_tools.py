import asyncio
import time

import pytest

from card_agent.domain.errors import CustomerNotFound, InvalidCategory, UpstreamTimeout
from card_agent.policy_checks import CHECKS
from card_agent.simulation import Simulation
from card_agent.tools.account_state import GetAccountState
from card_agent.tools.service_request import RaiseServiceRequest


class Sequence:
    """random() returns these values in turn. Below the failure rate means a timeout."""

    def __init__(self, *values):
        self.values = list(values)

    def random(self):
        return self.values.pop(0)


def test_contract_account_state(make_bank, accounts):
    assert make_bank().get_account_state("CUST-2000") == accounts["CUST-2000"]
    with pytest.raises(CustomerNotFound):
        make_bank().get_account_state("CUST-9999")
    with pytest.raises(UpstreamTimeout):
        make_bank(failure_rate=1).get_account_state("CUST-2000")


def test_contract_service_request(make_bank):
    result = make_bank().raise_service_request("CUST-2002", "DISPUTES", "Unknown shop")
    assert set(result) == {"request_id", "queue", "sla_hours"}
    assert result["request_id"].startswith("SR-")
    assert (result["queue"], result["sla_hours"]) == ("DISPUTES", 48)
    with pytest.raises(InvalidCategory):
        make_bank().raise_service_request("CUST-2002", "disputes", "wrong case")


def test_queues_come_from_the_routing_policy(make_bank):
    assert {q.name: q.sla_text for q in make_bank().queues.values()} == {
        "CARDS_URGENT": "4 hours",
        "DISPUTES": "2 working days",
        "SELFSERVE": "1 working day",
        "CREDIT_OPS": "3 working days",
        "PAYMENTS": "2 working days",
        "COMPLAINTS": "5 working days",
        "GENERAL": "1 working day",
    }


async def test_one_timeout_is_retried(make_bank, make_context):
    bank = make_bank(failure_rate=0.5, rng=Sequence(0.0, 0.9))
    ctx = make_context()
    result = await GetAccountState(bank, CHECKS, attempts=2).run(ctx, {})
    assert not result.is_error and ctx.degraded == []


async def test_two_timeouts_are_reported_and_give_no_evidence(make_bank, make_context):
    ctx = make_context(simulations=frozenset({Simulation.ACCOUNT_TIMEOUT}))
    result = await GetAccountState(make_bank(), CHECKS, attempts=2).run(ctx, {})
    assert result.is_error and result.evidence == []
    assert ctx.degraded == ["account_state"]


async def test_internal_fields_never_reach_the_model(make_bank, make_context):
    ctx = make_context("CUST-2006")
    result = await GetAccountState(make_bank(), CHECKS, attempts=1).run(ctx, {})
    sent = " ".join(f"{e.id} {e.title} {e.text}" for e in result.evidence).lower()
    for secret in ("saanvi", "vulnerab", "score", "720", "risk"):
        assert secret not in sent


async def test_separate_issues_get_separate_requests_but_a_repeat_does_not(make_bank, make_context):
    tool, ctx = RaiseServiceRequest(make_bank()), make_context()
    for summary in ("Petrol pump, Pune", "Hotel, Goa", "petrol pump,  Pune"):
        await tool.run(ctx, {"category": "DISPUTES", "summary": summary})
    assert len({r.request_id for r in ctx.requests}) == 2


async def test_the_same_request_sent_twice_at_once_is_raised_once(make_bank, make_context):
    bank = make_bank()
    raise_now = bank.raise_service_request

    def slow(*arguments):  # long enough for the second call to overtake the first
        time.sleep(0.05)
        return raise_now(*arguments)

    bank.raise_service_request = slow
    tool, ctx = RaiseServiceRequest(bank), make_context()
    same = {"category": "DISPUTES", "summary": "Petrol pump, Pune"}
    await asyncio.gather(tool.run(ctx, same), tool.run(ctx, same))
    assert len(ctx.requests) == 1


async def test_a_repair_reuses_requests_even_when_reworded(make_bank, make_context):
    tool, ctx = RaiseServiceRequest(make_bank()), make_context()
    for summary in ("Petrol pump, Pune", "Hotel, Goa"):
        await tool.run(ctx, {"category": "DISPUTES", "summary": summary})
    ctx.repairing = True
    again = await tool.run(ctx, {"category": "DISPUTES", "summary": "Unknown payment in Pune"})
    assert len(ctx.requests) == 2
    assert [e.id for e in again.evidence] == [f"request.{r.request_id}" for r in ctx.requests]
