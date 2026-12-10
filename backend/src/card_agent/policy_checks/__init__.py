"""Register policy checks here. Each one runs whenever an account is read."""

from card_agent.policy_checks import fees, interest, limit_increase
from card_agent.policy_checks.base import CheckResult, PolicyCheck, assert_anchors

CHECKS: tuple[PolicyCheck, ...] = (
    limit_increase.CHECK,
    fees.ANNUAL_FEE,
    fees.LATE_PAYMENT,
    interest.CHECK,
)

__all__ = ["CHECKS", "CheckResult", "PolicyCheck", "assert_anchors"]
