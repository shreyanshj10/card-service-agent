"""Composition root: the one place where concrete parts are chosen and wired together."""

import logging
from dataclasses import dataclass
from typing import Any

import anthropic

from card_agent.agent.agent import Agent
from card_agent.agent.conversations import ConversationStore
from card_agent.integrations.bank import BankTools, parse_queues
from card_agent.knowledge.ingest import load_corpus, parse_document
from card_agent.knowledge.retriever import Embedder, HybridRetriever, LocalEmbedder
from card_agent.llm.gateway import ModelGateway
from card_agent.observability.trace import TraceStore
from card_agent.policy_checks import CHECKS, assert_anchors
from card_agent.prompts import Prompt, load_prompt
from card_agent.settings import Settings
from card_agent.simulation import EXTRA_DOCUMENT, Simulation
from card_agent.tools import build_tools
from card_agent.tools.service_request import ROUTING_POLICY

log = logging.getLogger(__name__)
_DEFAULT: Any = object()


@dataclass(frozen=True)
class Container:
    settings: Settings
    agent: Agent
    bank: BankTools
    retriever: HybridRetriever
    traces: TraceStore
    prompt: Prompt
    tool_names: list[str]
    model_configured: bool


def build_container(
    settings: Settings | None = None, *, client: Any = None, embedder: Embedder | None = _DEFAULT
) -> Container:
    settings = settings or Settings()
    if embedder is _DEFAULT:
        embedder = _local_embedder(settings)

    passages = load_corpus(settings.data_dir / "policy_corpus", settings.as_of_date)
    assert_anchors(CHECKS, passages)
    retriever = HybridRetriever(passages, embedder)
    variants: dict[Simulation, HybridRetriever] = {}

    def retriever_for(simulations: frozenset[Simulation]) -> HybridRetriever:
        simulation = next((s for s in EXTRA_DOCUMENT if s in simulations), None)
        if simulation is None:
            return retriever
        if simulation not in variants:
            extra = EXTRA_DOCUMENT[simulation].read_text(encoding="utf-8")
            documents = [*passages, *parse_document(extra, settings.as_of_date)]
            variants[simulation] = HybridRetriever(documents, embedder)
        return variants[simulation]

    routing = "\n".join(p.text for p in passages if p.doc_id == ROUTING_POLICY)
    bank = BankTools(
        settings.data_dir / "accounts.json",
        parse_queues(routing),
        failure_rate=settings.account_failure_rate,
        latency_s=settings.account_latency_s,
    )
    key = settings.anthropic_api_key.get_secret_value() if settings.anthropic_api_key else None
    configured = bool(client or key)
    if not configured:
        log.warning("ANTHROPIC_API_KEY is not set. Every question will be handed to a person.")
    gateway = ModelGateway(
        client
        or anthropic.AsyncAnthropic(
            api_key=key or "not-configured", timeout=settings.model_timeout_s, max_retries=1
        ),
        [settings.primary_model, *settings.fallback_models],
        effort=settings.effort,
        max_tokens=settings.max_output_tokens,
        max_concurrency=settings.max_concurrent_model_calls,
        enabled=configured,
    )
    tools = build_tools(bank, settings)
    prompt = load_prompt(settings.prompt_version)
    traces = TraceStore(settings.var_dir / "traces")
    agent = Agent(
        settings=settings,
        gateway=gateway,
        tools=tools,
        bank=bank,
        retriever_for=retriever_for,
        prompt=prompt,
        conversations=ConversationStore(),
        traces=traces,
    )
    return Container(
        settings, agent, bank, retriever, traces, prompt, [t.name for t in tools], configured
    )


def _local_embedder(settings: Settings) -> Embedder | None:
    """Without the embedding model, keyword search alone still works. The trace records it."""
    try:
        return LocalEmbedder(settings.var_dir / "models")
    except Exception:  # fastembed raises many types: network, disk, ONNX runtime
        log.exception("Embedding model unavailable, continuing with keyword search only")
        return None
