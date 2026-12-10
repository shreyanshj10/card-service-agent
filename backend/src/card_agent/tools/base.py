"""What a tool is. To add one, subclass Tool and register it in tools/__init__.py."""

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from card_agent.domain.models import Evidence, EvidenceLedger, ServiceRequest
from card_agent.knowledge.retriever import HybridRetriever, SearchResult
from card_agent.simulation import Simulation


@dataclass
class TurnContext:
    """State of one customer turn. The customer id comes from the session, never from the model."""

    customer_id: str
    as_of: date
    retriever: HybridRetriever
    simulations: frozenset[Simulation] = frozenset()
    ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    searches: list[tuple[str, SearchResult]] = field(default_factory=list)
    requests: list[ServiceRequest] = field(default_factory=list)
    request_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    raised: dict[tuple[str, str], ServiceRequest] = field(default_factory=dict)
    staff_notes: list[str] = field(default_factory=list)
    degraded: list[str] = field(default_factory=list)
    repairing: bool = False  # True once a draft has been sent back to the model


@dataclass(frozen=True)
class ToolResult:
    """Evidence goes to the model and into the ledger. A message is guidance and not citable."""

    evidence: list[Evidence] = field(default_factory=list)
    message: str = ""
    is_error: bool = False


class Tool(ABC):
    name: str
    description: str
    # JSON schema properties. Every property is required.
    input_schema: dict[str, Any]

    @abstractmethod
    async def run(self, ctx: TurnContext, arguments: dict[str, Any]) -> ToolResult: ...

    def definition(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "strict": True,
            "input_schema": {
                "type": "object",
                "properties": self.input_schema,
                "required": list(self.input_schema),
                "additionalProperties": False,
            },
        }
