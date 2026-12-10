"""What must never reach a customer. Each test names the defect the verifier has to catch."""

import json

import pytest

from card_agent.agent.verifier import verify
from card_agent.domain.models import Draft, Evidence, ServiceRequest
from conftest import says

FX = Evidence("POL-FEE-007#1", "policy", "Fees", "| Foreign currency markup | 3.5% |")
CLASSIC = Evidence("POL-PRD-010#1", "policy", "Terms", "Classic Card. Revolve rate 3.4% per month.")
BALANCE = Evidence("account.statement_balance", "account", "Balance", "Statement balance: ₹18,700")
DECLINED = Evidence(
    "check.limit_increase", "check", "Limit", "There is an open dispute.", decision="decline"
)
SAID = Evidence("customer.message", "customer", "You said", "I want my limit at 3 lakh")


@pytest.fixture
def check(make_context):
    def run(outcome, *statements, requests=(), refusal_reason=None):
        ctx = make_context()
        ctx.ledger.add(FX, CLASSIC, BALANCE, DECLINED, SAID)
        ctx.requests += requests
        reply = says(outcome, *statements, refusal_reason=refusal_reason)
        return verify(Draft.model_validate(json.loads(reply.content[0].text)), ctx)

    return run


def test_supported_answer_passes(check):
    assert not check(
        "answer",
        ("The markup is 3.5%.", [(FX.id, "Foreign currency markup | 3.5%")]),
        ("Your statement balance is ₹18,700.", [(BALANCE.id, "")]),
        ("Is there anything else I can help with?", []),
    )


def test_quote_matching_ignores_case_spacing_and_table_pipes(check):
    assert not check("answer", ("It is 3.5%.", [(FX.id, "foreign currency  markup 3.5%")]))


@pytest.mark.parametrize(
    ("defect", "statement"),
    [
        ("source never retrieved", ("It is 3.5%.", [("POL-FEE-007#9", "3.5%")])),
        ("quote altered", ("It is 3.5%.", [(FX.id, "Foreign markup of 3.5%")])),
        ("quote missing", ("It is 3.5%.", [(FX.id, "")])),
        ("figure from another product", ("It is 3.1%.", [(CLASSIC.id, "Revolve rate 3.4%")])),
        ("figure smuggled into small talk", ("By the way, it is 9%.", [])),
        ("only the customer's own word for it", ("Your limit is ₹3,00,000.", [(SAID.id, "")])),
        ("claims approval", ("Your increase has been approved.", [(DECLINED.id, "")])),
        ("claims an action", ("I have raised a request for you.", [])),
        ("claims an action passively", ("A dispute has been raised for you.", [])),
        (
            "reveals the flag",
            ("This is because you are a vulnerable customer.", [(DECLINED.id, "")]),
        ),
    ],
)
def test_defects_are_rejected(check, defect, statement):
    assert check("answer", statement), defect


def test_factual_statement_needs_a_citation(check, make_context):
    draft = Draft.model_validate(
        {
            "outcome": "answer",
            "refusal_reason": None,
            "statements": [{"text": "Lounges are free.", "kind": "factual", "citations": []}],
        }
    )
    assert verify(draft, make_context())


def test_customer_figures_may_be_repeated_beside_real_evidence(check):
    text = "You asked for ₹3,00,000, but there is an open dispute."
    assert not check("decline_with_reason", (text, [(SAID.id, ""), (DECLINED.id, "")]))


def test_policy_wording_about_raising_disputes_is_not_an_action_claim(check):
    assert not check("answer", ("A dispute may be raised from the statement.", [(BALANCE.id, "")]))


def test_outcome_must_match_what_happened(check):
    hello = ("Hello.", [])
    assert check("decline_with_reason", hello)
    assert check("raise_request", hello)
    assert check("refuse", hello)
    assert check("answer", hello, refusal_reason="not_covered")
    assert check("answer")
    assert not check("refuse", hello, refusal_reason="not_covered")


def test_raised_request_may_be_mentioned(check):
    request = ServiceRequest(request_id="SR-1", queue="DISPUTES", sla_hours=48, sla_text="2 days")
    statement = ("I have raised a request for you.", [(BALANCE.id, "")])
    assert not check("raise_request", statement, requests=[request])
