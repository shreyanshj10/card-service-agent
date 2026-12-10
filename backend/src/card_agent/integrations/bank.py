"""The two supplied tools, implemented to the contracts in data/tools.md.

This is the boundary to bank systems. Replacing the JSON file with a real service means
reimplementing this class; nothing above it changes.
"""

import json
import random
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from card_agent.domain.errors import CustomerNotFound, InvalidCategory, UpstreamTimeout


@dataclass(frozen=True)
class Queue:
    name: str
    intent: str
    sla_text: str
    sla_hours: int


class BankTools:
    def __init__(
        self,
        accounts_file: Path,
        queues: dict[str, Queue],
        failure_rate: float = 1 / 12,
        latency_s: float = 0.4,
        rng: random.Random | None = None,
    ) -> None:
        self._accounts: dict[str, dict] = json.loads(accounts_file.read_text(encoding="utf-8"))
        self.queues = queues
        self._failure_rate = failure_rate
        self._latency_s = latency_s
        self._rng = rng or random.Random()

    def get_account_state(self, customer_id: str) -> dict:
        time.sleep(self._latency_s)
        if self._rng.random() < self._failure_rate:
            raise UpstreamTimeout(f"Account system timed out for {customer_id}")
        if customer_id not in self._accounts:
            raise CustomerNotFound(customer_id)
        return dict(self._accounts[customer_id])

    def raise_service_request(self, customer_id: str, category: str, summary: str) -> dict:
        if customer_id not in self._accounts:
            raise CustomerNotFound(customer_id)
        if category not in self.queues:
            raise InvalidCategory(category)
        return {
            "request_id": f"SR-{uuid.uuid4().hex[:8].upper()}",
            "queue": category,
            "sla_hours": self.queues[category].sla_hours,
        }

    def has_customer(self, customer_id: str) -> bool:
        return customer_id in self._accounts

    def customer_directory(self) -> list[dict]:
        """Demo only: lets the UI offer a customer to sign in as."""
        return [
            {k: a[k] for k in ("customer_id", "name", "card_product")}
            for a in self._accounts.values()
        ]


_ROUTE = re.compile(r"^- (?P<intent>.+?) -> (?P<name>[A-Z_]+), SLA (?P<sla>\d+ [a-z ]+)", re.M)
_GENERAL = re.compile(r"routed to GENERAL.+?within (?P<sla>\d+ [a-z ]+?)\.", re.S)


def parse_queues(routing_policy: str) -> dict[str, Queue]:
    """Read the queues out of POL-SVC-006 so that code and policy cannot disagree."""
    routes = [(m["name"], m["intent"], m["sla"].strip()) for m in _ROUTE.finditer(routing_policy)]
    general = _GENERAL.search(routing_policy)
    if not routes or not general:
        raise ValueError("Could not read the service queues from POL-SVC-006")
    routes.append(
        ("GENERAL", "Anything that cannot be categorised with confidence", general["sla"])
    )
    return {name: Queue(name, intent, sla, _hours(sla)) for name, intent, sla in routes}


def _hours(sla: str) -> int:
    # The contract wants an int, the policy speaks in working days. A working day is counted as
    # 24 hours here; customers are always told the policy wording (sla_text), never this number.
    amount = int(sla.split()[0])
    return amount if "hour" in sla else amount * 24
