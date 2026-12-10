"""Types shared by every layer. Nothing in here does I/O."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Outcome(StrEnum):
    ANSWER = "answer"
    DECLINE = "decline_with_reason"
    RAISE_REQUEST = "raise_request"
    REFUSE = "refuse"


class RefusalReason(StrEnum):
    # Chosen by the model
    NOT_COVERED = "not_covered"
    NOT_DISCLOSABLE = "not_disclosable"
    UNSAFE_INSTRUCTION = "unsafe_instruction"
    ACCOUNT_UNAVAILABLE = "account_unavailable"
    # Chosen by code
    VERIFICATION_FAILED = "verification_failed"
    SERVICE_UNAVAILABLE = "service_unavailable"


# ---------------------------------------------------------------- evidence

EvidenceKind = Literal["policy", "account", "check", "request", "customer"]


@dataclass(frozen=True)
class Evidence:
    """One thing the agent is allowed to cite in this turn."""

    id: str
    kind: EvidenceKind
    title: str
    text: str
    # Policy documents that stand behind this evidence. Recorded in the trace, not shown to the
    # customer: a vulnerable customer must not learn of their flag from a citation.
    policy_refs: tuple[str, ...] = ()
    # Set on checks only.
    decision: str | None = None
    reason_codes: tuple[str, ...] = ()


class EvidenceLedger:
    """Everything gathered this turn. If it is not in the ledger it cannot be cited."""

    def __init__(self) -> None:
        self._items: dict[str, Evidence] = {}

    def add(self, *items: Evidence) -> None:
        for item in items:
            self._items[item.id] = item

    def get(self, evidence_id: str) -> Evidence | None:
        return self._items.get(evidence_id)

    def of_kind(self, kind: EvidenceKind) -> list[Evidence]:
        return [e for e in self._items.values() if e.kind == kind]


# ---------------------------------------------------------------- what the model must return


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DraftCitation(_Strict):
    source_id: str = Field(description="The id of an evidence item given to you in this turn.")
    quote: str = Field(
        description="For POL- sources: words copied exactly from that source. Otherwise empty."
    )


class DraftStatement(_Strict):
    text: str = Field(description="One or two plain sentences addressed to the customer.")
    kind: Literal["factual", "conversational"]
    citations: list[DraftCitation]


class Draft(_Strict):
    outcome: Outcome
    refusal_reason: (
        Literal["not_covered", "not_disclosable", "unsafe_instruction", "account_unavailable"]
        | None
    )
    statements: list[DraftStatement]


# ---------------------------------------------------------------- what the caller receives


class Citation(BaseModel):
    source_id: str
    kind: EvidenceKind
    title: str
    quote: str


class Statement(BaseModel):
    text: str
    kind: Literal["factual", "conversational"]
    citations: list[Citation] = []


class ServiceRequest(BaseModel):
    request_id: str
    queue: str
    sla_hours: int
    sla_text: str


class AgentResponse(BaseModel):
    conversation_id: str
    trace_id: str
    outcome: Outcome
    refusal_reason: RefusalReason | None = None
    statements: list[Statement]
    reason_codes: list[str] = []
    service_requests: list[ServiceRequest] = []
    degraded: list[str] = Field(
        default=[], description="Dependencies that failed while answering, if any."
    )

    @property
    def text(self) -> str:
        return " ".join(s.text for s in self.statements)
