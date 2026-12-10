"""Interest for one month when the whole statement balance is carried over."""

from collections.abc import Mapping
from datetime import date

from card_agent.domain.text import inr
from card_agent.policy_checks.base import CheckResult, PolicyCheck

MONTHLY_RATE_PERCENT = {"Classic": 3.4, "Signature": 3.1}


def monthly_interest(account: Mapping, as_of: date) -> CheckResult | None:
    rate = MONTHLY_RATE_PERCENT.get(account["card_product"])
    if rate is None:
        return None
    balance = account["statement_balance"]
    # The policy gives a rate and no method, so this is an estimate and has to say so.
    return CheckResult(
        "monthly_interest",
        "Interest on a carried balance",
        "info",
        f"Carrying the full statement balance of {inr(balance)} for one month at {rate}% per "
        f"month costs about {inr(balance * rate / 100)} in interest. This is an estimate: the "
        "policy does not describe daily calculation or taxes.",
        ("POL-PRD-010",),
    )


CHECK = PolicyCheck(
    monthly_interest,
    {"POL-PRD-010": ("Revolve rate 3.4% per month", "Revolve rate 3.1% per month")},
)
