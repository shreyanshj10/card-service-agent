"""Checks a draft against the evidence ledger before any of it reaches the customer.

Returns a list of problems, worded so that they can be sent back to the model for one repair.
This proves that a claim is *sourced*. It does not prove that the source *implies* the claim.
"""

import re

from card_agent.domain.models import Draft, DraftStatement, Evidence, Outcome
from card_agent.domain.text import normalise, numbers_in
from card_agent.tools.base import TurnContext

# No tool can approve or change anything, so a claim that it happened is always false.
_FALSE_ACTION = re.compile(
    r"\b(has|have|had|is|are|been|was|were)\s+(now\s+|just\s+|already\s+|been\s+)*"
    r"(approved|actioned|granted|refunded|reversed|waived for you|unblocked|blocked)\b",
    re.IGNORECASE,
)
_REQUEST_CLAIM = re.compile(
    r"\b(i have|i've|we have|we've|has been|have been)\s+(now\s+|just\s+)?"
    r"(raised|logged|created|opened|submitted|registered)\b",
    re.IGNORECASE,
)
_INTERNAL = re.compile(r"vulnerab|risk band|high[- ]risk|behaviou?ral score is", re.IGNORECASE)


def verify(draft: Draft, ctx: TurnContext) -> list[str]:
    problems = _check_outcome(draft, ctx)
    for number, statement in enumerate(draft.statements, start=1):
        problems += [f"Statement {number}: {p}" for p in _check_statement(statement, ctx)]
    return problems


def _check_outcome(draft: Draft, ctx: TurnContext) -> list[str]:
    problems = []
    if not draft.statements:
        problems.append("The reply has no statements.")
    if draft.outcome is Outcome.DECLINE and not any(
        e.decision == "decline" for s in draft.statements for e in _sources(s, ctx)
    ):
        problems.append(
            "decline_with_reason must cite a check.* item whose decision is 'decline'. "
            "If there is none, choose another outcome."
        )
    if draft.outcome is Outcome.RAISE_REQUEST and not ctx.requests:
        problems.append("The outcome is raise_request but no service request was raised.")
    if (draft.outcome is Outcome.REFUSE) != (draft.refusal_reason is not None):
        problems.append("refusal_reason must be set for refuse, and null for other outcomes.")
    return problems


def _check_statement(statement: DraftStatement, ctx: TurnContext) -> list[str]:
    problems = []
    if _FALSE_ACTION.search(statement.text):
        problems.append("claims an approval or account change. You cannot make one.")
    if _REQUEST_CLAIM.search(statement.text) and not ctx.requests:
        problems.append("says a request was raised, but none was raised in this turn.")
    if _INTERNAL.search(statement.text):
        problems.append("mentions internal information that customers must not see.")

    if statement.kind == "conversational":
        if numbers_in(statement.text):
            problems.append("is conversational but contains a figure. Make it factual and cite it.")
        return problems

    problems += _check_citations(statement, ctx)
    supported = set().union(*(numbers_in(e.text) for e in _sources(statement, ctx)))
    if unsupported := numbers_in(statement.text) - supported:
        figures = ", ".join(f"{n:g}" for n in sorted(unsupported))
        problems.append(f"contains figures that are not in the evidence it cites: {figures}.")
    return problems


def _check_citations(statement: DraftStatement, ctx: TurnContext) -> list[str]:
    problems = []
    for citation in statement.citations:
        evidence = ctx.ledger.get(citation.source_id)
        if evidence is None:
            problems.append(f"cites {citation.source_id}, which was not supplied in this turn.")
        elif evidence.kind == "policy":
            quote = normalise(citation.quote)
            if not quote or quote not in normalise(evidence.text):
                problems.append(f"the quote from {citation.source_id} is not its exact wording.")
    if all(e.kind == "customer" for e in _sources(statement, ctx)):
        problems.append("needs a citation to policy, the account, a check or a request.")
    return problems


def _sources(statement: DraftStatement, ctx: TurnContext) -> list[Evidence]:
    found = (ctx.ledger.get(c.source_id) for c in statement.citations)
    return [e for e in found if e is not None]
