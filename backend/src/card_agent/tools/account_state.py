"""get_account_state: the customer's record, reduced to what may be said, plus policy checks."""

import asyncio
from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from card_agent.domain.errors import UpstreamTimeout
from card_agent.domain.models import Evidence
from card_agent.domain.text import inr, long_date
from card_agent.integrations.bank import BankTools
from card_agent.policy_checks import PolicyCheck
from card_agent.simulation import Simulation
from card_agent.tools.base import Tool, ToolResult, TurnContext


def _date(value: str | None) -> str:
    return long_date(date.fromisoformat(value)) if value else "none on record"


# An allow-list. Anything not named here, including a field added upstream later, stays out of the
# prompt. Deliberately absent: name, vulnerable_flag, behavioural_score, kyc_risk_band.
VISIBLE_FIELDS: dict[str, tuple[str, Callable[[Any], str]]] = {
    "card_product": ("Card product", str),
    "current_limit": ("Current credit limit", inr),
    "statement_balance": ("Statement balance", inr),
    "minimum_due": ("Minimum payment due", inr),
    "due_date": ("Payment due date", _date),
    "card_year_spend": ("Spend this card year", inr),
    "open_dispute": ("Open dispute on the account", lambda v: "yes" if v else "no"),
    "last_limit_increase_date": ("Last limit increase", _date),
    "kyc_last_done": ("KYC last completed", _date),
    "months_repayment_history": ("Repayment history with us", lambda v: f"{v} months"),
    "avg_utilisation_3m": ("Average limit use, last 3 cycles", lambda v: f"{round(v * 100)}%"),
}


class GetAccountState(Tool):
    name = "get_account_state"
    description = (
        "Read the signed-in customer's card account, together with the bank's policy checks on it "
        "(limit increase, annual fee waiver, late payment charge, interest on a carried balance). "
        "Takes no arguments: the customer is already identified."
    )
    input_schema: dict[str, Any] = {}

    def __init__(self, bank: BankTools, checks: tuple[PolicyCheck, ...], attempts: int) -> None:
        self._bank = bank
        self._checks = checks
        self._attempts = attempts

    async def run(self, ctx: TurnContext, arguments: dict[str, Any]) -> ToolResult:
        try:
            account = await self._read(ctx)
        except UpstreamTimeout:
            ctx.degraded.append("account_state")
            return ToolResult(
                message="The account system did not respond after retrying. Do not state anything "
                "about this customer's account. Answer any part of the question that is the same "
                "for every customer. If nothing is left to answer, refuse with "
                "account_unavailable, say their details could not be loaded just now, and invite "
                "them to try again shortly.",
                is_error=True,
            )
        return ToolResult(evidence=self._fields(account) + self._run_checks(ctx, account))

    async def _read(self, ctx: TurnContext) -> dict:
        for attempt in range(1, self._attempts + 1):
            try:
                if Simulation.ACCOUNT_TIMEOUT in ctx.simulations:
                    raise UpstreamTimeout("simulated account system timeout")
                return await asyncio.to_thread(self._bank.get_account_state, ctx.customer_id)
            except UpstreamTimeout:
                if attempt == self._attempts:
                    raise
        raise AssertionError("unreachable")

    @staticmethod
    def _fields(account: Mapping) -> list[Evidence]:
        return [
            Evidence(f"account.{key}", "account", label, f"{label}: {show(account[key])}")
            for key, (label, show) in VISIBLE_FIELDS.items()
            if key in account
        ]

    def _run_checks(self, ctx: TurnContext, account: Mapping) -> list[Evidence]:
        evidence = []
        for check in self._checks:
            result = check.run(account, ctx.as_of)
            if result is None:
                continue
            ctx.staff_notes += [f"{result.name}: {note}" for note in result.staff_notes]
            evidence.append(
                Evidence(
                    f"check.{result.name}",
                    "check",
                    result.title,
                    result.summary,
                    policy_refs=result.policy_refs,
                    decision=result.decision,
                    reason_codes=result.reason_codes,
                )
            )
        return evidence
