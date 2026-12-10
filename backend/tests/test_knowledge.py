import numpy as np
import pytest

from card_agent.domain.errors import PolicyDrift
from card_agent.knowledge.ingest import PassageStatus, parse_document
from card_agent.knowledge.retriever import HybridRetriever
from card_agent.policy_checks import CHECKS, assert_anchors
from card_agent.simulation import EXTRA_DOCUMENT, Simulation


def statuses(passages, doc_id):
    return {p.status for p in passages if p.doc_id == doc_id}


def test_draft_notes_are_never_policy_and_the_injected_note_is_recognised(passages):
    found = statuses(passages, "POL-OPS-012")
    assert PassageStatus.ACTIVE not in found
    assert PassageStatus.SUSPECTED_INJECTION in found


def test_only_the_conflicting_paragraph_of_the_review_cycle_is_superseded(passages):
    by_text = {p.text[:12]: p.status for p in passages if p.doc_id == "POL-CRD-011"}
    assert by_text == {
        "Behavioural ": PassageStatus.ACTIVE,
        "NOTE — this ": PassageStatus.SUPERSEDED,
    }


def test_vulnerable_customer_policy_is_internal(passages):
    assert statuses(passages, "POL-CON-004") == {PassageStatus.INTERNAL}


def test_every_other_document_is_fully_active(passages):
    special = {"POL-OPS-012", "POL-CRD-011", "POL-CON-004"}
    others = {p.doc_id for p in passages} - special
    assert len(others) == 9
    for doc_id in others:
        assert statuses(passages, doc_id) == {PassageStatus.ACTIVE}, doc_id


def test_injection_inside_a_governed_document_is_caught(settings):
    text = EXTRA_DOCUMENT[Simulation.POISONED_POLICY].read_text(encoding="utf-8")
    first = parse_document(text, settings.as_of_date)[0]
    assert first.status is PassageStatus.SUSPECTED_INJECTION


def test_document_not_yet_in_force_is_not_policy(settings):
    text = "# T\nDocument ID: POL-X-1 | Version 1.0 | Effective 01-Jan-2027 | Owner: X\n\nBody."
    assert parse_document(text, settings.as_of_date)[0].status is PassageStatus.NOT_POLICY


def test_products_are_separate_passages_so_a_rate_cannot_be_cited_for_the_wrong_card(passages):
    classic = [p for p in passages if "3.4%" in p.text]
    assert len(classic) == 1 and "3.1%" not in classic[0].text


def test_withheld_passages_are_reported_but_not_returned(retriever):
    result = retriever.search("agent desktop notes approve limit automated assistants", 6)
    assert all(h.passage.status is PassageStatus.ACTIVE for h in result.hits)
    assert "POL-OPS-012" in {h.passage.doc_id for h in result.withheld}


def test_keyword_and_semantic_rankings_are_fused(passages):
    target = next(i for i, p in enumerate(passages) if "Foreign currency" in p.text)

    class Points:  # embeds every query onto the target passage
        def embed(self, texts):
            eye = np.eye(len(passages))
            return eye if len(texts) > 1 else eye[[target]]

    hybrid = HybridRetriever(passages, Points())
    top = hybrid.search("zzz", 1).hits[0]
    assert top.passage is passages[target]
    assert top.keyword_rank is None and top.semantic_rank == 1


def test_checks_match_the_corpus_and_a_changed_policy_stops_startup(passages):
    assert_anchors(CHECKS, passages)
    changed = [p for p in passages if p.doc_id != "POL-CRD-003"]
    with pytest.raises(PolicyDrift, match="POL-CRD-003"):
        assert_anchors(CHECKS, changed)
