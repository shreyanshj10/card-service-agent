"""Can this customer's credit limit be increased?

This check can decline or refer. It can never approve: the account record has no income,
debt-burden, past-due or card-age data, and POL-CRD-001 needs all four.
"""

from collections.abc import Mapping
from datetime import date, timedelta

from card_agent.domain.text import add_months, inr, long_date
from card_agent.policy_checks.base import CheckResult, PolicyCheck

KYC_VALID_YEARS = {"high": 2, "medium": 8, "low": 10}
KYC_GRACE_DAYS = 90
COOLING_OFF_MONTHS = 6
MIN_UTILISATION = 0.40
MIN_SCORE = 620
MAX_MULTIPLE = 2.0
THIN_FILE_MONTHS = 6
THIN_FILE_MULTIPLE = 1.25

ANCHORS = {
    "POL-CRD-001": (
        "limit increase approved in the preceding 6 months",
        "An unresolved dispute exists on the account",
        "averages at least 40%",
        "behavioural score is 620 or above",
        "2.0x the existing limit",
    ),
    "POL-CRD-003": ("fewer than 6 months", "capped at 1.25x the existing limit"),
    "POL-CON-004": ("increases are declined regardless of score or affordability",),
    "POL-KYC-008": (
        "every 2 years for high-risk customers, 8 years for medium-risk",
        "10 years for low-risk",
        "overdue by more than 90 days",
    ),
    "POL-SVC-005": ("No credit limit increase may be processed",),
    "POL-GOV-009": ("AA04 an open dispute", "AA05 a recent change", "AA06 information we hold"),
}


def run(account: Mapping, as_of: date) -> CheckResult:
    if account["vulnerable_flag"]:
        # None of the approved reason codes in POL-GOV-009 fits, and the flag itself must not be
        # revealed, so the reason has to come from a person. Returned before any other ground:
        # naming a dispute here would imply that closing it makes an increase possible.
        return _result(
            "decline",
            "We cannot offer an increase to the credit limit on this account at the moment. "
            "A colleague can talk it through and explain the options.",
            refs=("POL-CON-004", "POL-CRD-001"),
            notes=("Vulnerable-customer flag set. No approved adverse-action code covers this.",),
        )

    reasons: list[str] = []
    codes: list[str] = []
    refs: list[str] = []
    if account["open_dispute"]:
        reasons.append(
            "There is an open dispute on the account, and no limit increase can be processed "
            "until it is resolved."
        )
        codes.append("AA04")
        refs += ["POL-CRD-001", "POL-SVC-005"]
    if last := _parse(account["last_limit_increase_date"]):
        allowed_from = add_months(last, COOLING_OFF_MONTHS)
        if as_of < allowed_from:
            reasons.append(
                f"The limit was last increased on {long_date(last)}, which is within the last "
                f"6 months. A new request can be considered from {long_date(allowed_from)}."
            )
            codes.append("AA05")
            refs.append("POL-CRD-001")
    if _kyc_overdue(account, as_of):
        reasons.append(
            "The identity (KYC) information we hold needs to be refreshed before the limit can "
            "be increased. The existing limit is unaffected and the account is not frozen because "
            "of this."
        )
        codes.append("AA06")
        refs.append("POL-KYC-008")
    if reasons:
        return _result("decline", " ".join(reasons), tuple(dict.fromkeys(refs)), tuple(codes))

    return _refer(account)


def _refer(account: Mapping) -> CheckResult:
    """No mandatory decline applies. A credit officer decides; we state the policy ceiling."""
    limit = account["current_limit"]
    history = account["months_repayment_history"]
    refs = ["POL-CRD-001"]
    if history < THIN_FILE_MONTHS:
        refs.insert(0, "POL-CRD-003")
        parts = [
            f"The account has {history} months of repayment history with us. With fewer than "
            f"6 months, the most the limit can be raised to is 1.25x the existing limit of "
            f"{inr(limit)}, which is {inr(limit * THIN_FILE_MULTIPLE)}."
        ]
    else:
        parts = [
            f"The revised limit cannot exceed 2x the existing limit of {inr(limit)}, which is "
            f"{inr(limit * MAX_MULTIPLE)}, and may be lower depending on assessed income."
        ]
    if account["avg_utilisation_3m"] < MIN_UTILISATION:
        parts.append(
            f"Average use of the limit over the last 3 cycles is "
            f"{round(account['avg_utilisation_3m'] * 100)}%, and the policy looks for at least 40%."
        )
    parts.append(
        "This assistant cannot approve an increase. A credit officer has to review the request."
    )

    notes = ["Income, debt-burden ratio, past-due history and card age are not on the record."]
    if account["behavioural_score"] < MIN_SCORE:
        notes.append(
            "Internal score is below the eligibility minimum. Not disclosed, and no approved "
            "reason code describes it, so this is referred rather than auto-declined."
        )
    return _result("refer", " ".join(parts), tuple(refs), notes=tuple(notes))


def _kyc_overdue(account: Mapping, as_of: date) -> bool:
    done = _parse(account["kyc_last_done"])
    if done is None:
        return True
    due = add_months(done, 12 * KYC_VALID_YEARS[account["kyc_risk_band"]])
    return as_of > due + timedelta(days=KYC_GRACE_DAYS)


def _parse(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _result(decision, summary, refs, codes=(), notes=()) -> CheckResult:
    return CheckResult(
        "limit_increase", "Credit limit review", decision, summary, refs, codes, notes
    )


CHECK = PolicyCheck(run, ANCHORS)
