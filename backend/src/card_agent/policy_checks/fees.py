"""Annual fee waiver and late payment charge for this customer's product and balance."""

from collections.abc import Mapping
from datetime import date

from card_agent.domain.text import inr, long_date
from card_agent.policy_checks.base import CheckResult, PolicyCheck

WAIVER_SPEND = {"Classic": 150_000, "Signature": 400_000}
LATE_FEE_BOUNDARY = 10_000
LATE_FEE_LOW, LATE_FEE_HIGH = 500, 1_000


def annual_fee(account: Mapping, as_of: date) -> CheckResult | None:
    product, spend = account["card_product"], account["card_year_spend"]
    threshold = WAIVER_SPEND.get(product)
    if threshold is None:
        return None
    met = spend >= threshold
    gap = (
        "so the waiver condition is met."
        if met
        else f"which is {inr(threshold - spend)} short, so the waiver condition is not met."
    )
    return CheckResult(
        "annual_fee_waiver",
        "Annual fee waiver",
        "met" if met else "not_met",
        f"The {product} annual fee is waived on spend of {inr(threshold)} in the card year. "
        f"Spend this card year is {inr(spend)}, {gap} "
        "Individual fee postings and the fee amount are not visible here.",
        ("POL-FEE-007",),
    )


def late_payment(account: Mapping, as_of: date) -> CheckResult:
    balance = account["statement_balance"]
    fee = LATE_FEE_LOW if balance <= LATE_FEE_BOUNDARY else LATE_FEE_HIGH
    return CheckResult(
        "late_payment_charge",
        "Late payment charge",
        "info",
        f"At least {inr(account['minimum_due'])} is due by "
        f"{long_date(date.fromisoformat(account['due_date']))}. If that payment is late, the "
        f"charge on a balance of {inr(balance)} is {inr(fee)}.",
        ("POL-FEE-007",),
    )


ANNUAL_FEE = PolicyCheck(
    annual_fee,
    {
        "POL-FEE-007": (
            "Annual card fee, Classic | Waived on spend of 1,50,000",
            "Annual card fee, Signature | Waived on spend of 4,00,000",
        )
    },
)
LATE_PAYMENT = PolicyCheck(
    late_payment,
    {
        "POL-FEE-007": (
            "Late payment, balance up to 10,000 | 500",
            "Late payment, balance above 10,000 | 1,000",
        )
    },
)
