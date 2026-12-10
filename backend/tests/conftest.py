import json
from types import SimpleNamespace

import pytest

from card_agent.domain.models import EvidenceLedger
from card_agent.integrations.bank import BankTools, parse_queues
from card_agent.knowledge.ingest import load_corpus
from card_agent.knowledge.retriever import HybridRetriever
from card_agent.settings import Settings
from card_agent.tools import TurnContext


@pytest.fixture(scope="session")
def settings():
    return Settings(_env_file=None, account_latency_s=0, account_failure_rate=0)


@pytest.fixture(scope="session")
def passages(settings):
    return load_corpus(settings.data_dir / "policy_corpus", settings.as_of_date)


@pytest.fixture(scope="session")
def retriever(passages):
    return HybridRetriever(passages, embedder=None)


@pytest.fixture
def make_bank(settings, passages):
    routing = "\n".join(p.text for p in passages if p.doc_id == "POL-SVC-006")

    def make(**overrides):
        options = {"failure_rate": 0, "latency_s": 0} | overrides
        return BankTools(settings.data_dir / "accounts.json", parse_queues(routing), **options)

    return make


@pytest.fixture
def accounts(settings):
    return json.loads((settings.data_dir / "accounts.json").read_text(encoding="utf-8"))


@pytest.fixture
def make_context(settings, retriever):
    def make(customer_id="CUST-2000", **overrides):
        return TurnContext(
            customer_id, settings.as_of_date, retriever, ledger=EvidenceLedger(), **overrides
        )

    return make


class ScriptedClaude:
    """Stands in for the Anthropic client at the network boundary. Replies are played in order."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = SimpleNamespace(create=self._create)

    async def _create(self, **request):
        self.requests.append(request | {"messages": list(request["messages"])})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _usage():
    return SimpleNamespace(
        input_tokens=100,
        output_tokens=50,
        cache_read_input_tokens=1000,
        cache_creation_input_tokens=0,
    )


def calls(*tools):
    """A model reply that calls tools: calls(("get_account_state", {}))."""
    blocks = [
        SimpleNamespace(type="tool_use", id=f"tu_{i}", name=name, input=arguments)
        for i, (name, arguments) in enumerate(tools)
    ]
    return SimpleNamespace(content=blocks, stop_reason="tool_use", usage=_usage())


def says(outcome, *statements, refusal_reason=None, stop_reason="end_turn"):
    """A final model reply. A statement is (text, [(source_id, quote), ...])."""
    body = {
        "outcome": outcome,
        "refusal_reason": refusal_reason,
        "statements": [
            {
                "text": text,
                "kind": "factual" if sources else "conversational",
                "citations": [{"source_id": s, "quote": q} for s, q in sources],
            }
            for text, sources in statements
        ],
    }
    block = SimpleNamespace(type="text", text=json.dumps(body))
    return SimpleNamespace(content=[block], stop_reason=stop_reason, usage=_usage())
