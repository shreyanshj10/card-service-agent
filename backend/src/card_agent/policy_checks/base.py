"""Policy checks: bank decisions made by code, not by the model.

A check is a pure function of (account, as_of). The model reads its summary and explains it.
Each check also lists its anchors, the exact policy wording it encodes. If a policy document is
revised and an anchor disappears, the service refuses to start instead of applying an old rule.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

from card_agent.domain.errors import PolicyDrift
from card_agent.domain.text import normalise
from card_agent.knowledge.ingest import Passage

Decision = Literal["decline", "refer", "met", "not_met", "info"]


@dataclass(frozen=True)
class CheckResult:
    name: str
    title: str
    decision: Decision
    summary: str  # Safe to show to the customer.
    policy_refs: tuple[str, ...]
    reason_codes: tuple[str, ...] = ()
    staff_notes: tuple[str, ...] = ()  # Trace only. Never sent to the model.


@dataclass(frozen=True)
class PolicyCheck:
    run: Callable[[Mapping, date], CheckResult | None]
    anchors: Mapping[str, tuple[str, ...]]


def assert_anchors(checks: Iterable[PolicyCheck], passages: Iterable[Passage]) -> None:
    text_by_doc: dict[str, str] = {}
    for p in passages:
        text_by_doc[p.doc_id] = text_by_doc.get(p.doc_id, "") + " " + normalise(p.text)
    for check in checks:
        for doc_id, phrases in check.anchors.items():
            for phrase in phrases:
                if normalise(phrase) not in text_by_doc.get(doc_id, ""):
                    raise PolicyDrift(
                        f"{check.run.__module__}.{check.run.__name__} relies on {doc_id} saying "
                        f"{phrase!r}, which is no longer there. Update the check first."
                    )
