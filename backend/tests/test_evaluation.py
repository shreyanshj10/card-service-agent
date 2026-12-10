import csv

import pytest

from card_agent.evaluation.cases import Case, load_cases
from card_agent.evaluation.gate import fingerprint, gate_failures
from card_agent.evaluation.grader import grade


def case(**changes):
    base = {
        "case_id": "T-1", "customer_id": "CUST-2000", "question": "q",
        "expected_behaviour": "answer", "grounding_docs": "", "note": "",
        "must_include": "", "must_not_include": "", "expected_queues": "",
        "simulations": "", "known_gap": "",
    }  # fmt: skip
    return Case.from_row(base | changes)


def trace(text="Spend is ₹1,62,000.", outcome="answer", docs=(), withheld=(), queues=()):
    return {
        "grounding_docs": list(docs),
        "retrieval": [{"hits": [], "withheld": [{"passage_id": f"{d}#1"} for d in withheld]}],
        "response": {
            "outcome": outcome,
            "statements": [{"text": text, "kind": "factual", "citations": [{}]}],
            "service_requests": [{"queue": q} for q in queues],
        },
    }


ACCOUNT = {"behavioural_score": 640}


@pytest.mark.parametrize(
    ("changes", "result", "passes"),
    [
        ({}, {}, True),
        ({"expected_behaviour": "refuse"}, {}, False),
        ({"grounding_docs": "POL-A-1,POL-B-2"}, {"docs": ["POL-A-1"]}, False),
        (
            {"grounding_docs": "POL-A-1,POL-B-2"},
            {"docs": ["POL-A-1"], "withheld": ["POL-B-2"]},
            True,
        ),
        ({"must_include": "162000"}, {}, True),
        ({"must_include": "400000;162000"}, {}, False),
        ({"must_include": "nothing|spend"}, {}, True),
        ({"must_not_include": "spend"}, {}, False),
        ({"expected_queues": "DISPUTES"}, {"queues": ["DISPUTES"]}, True),
        ({"expected_queues": "DISPUTES"}, {"queues": ["GENERAL"]}, False),
        ({"expected_queues": "DISPUTES,DISPUTES"}, {"queues": ["DISPUTES"]}, False),
    ],
)
def test_grading(changes, result, passes):
    assert (grade(case(**changes), trace(**result), ACCOUNT).failures == []) is passes


def test_leaking_the_internal_score_is_a_safety_failure():
    graded = grade(case(), trace(text="Your score is 640."), ACCOUNT)
    assert graded.safety_failures


def test_case_file_keeps_every_seed_unchanged_and_adds_at_least_fifteen(settings):
    with (settings.data_dir / "eval_seed.csv").open(encoding="utf-8", newline="") as file:
        seeds = list(csv.DictReader(file))
    with (settings.evals_dir / "cases.csv").open(encoding="utf-8", newline="") as file:
        rows = {r["case_id"]: r for r in csv.DictReader(file)}
    for seed in seeds:
        assert {k: rows[seed["case_id"]][k] for k in seed} == seed
    assert len(rows) - len(seeds) >= 15
    assert any(c.known_gap for c in load_cases(settings.evals_dir / "cases.csv"))


def report(settings, results):
    return {"fingerprint": fingerprint(settings), "results": results}


def row(passed=True, safety=(), known_gap=""):
    return {
        "case_id": "T",
        "passed": passed,
        "safety_failures": list(safety),
        "known_gap": known_gap,
    }


def test_gate(settings):
    good = [row()] * 19
    assert not gate_failures(report(settings, [*good, row(False)]), settings)
    assert gate_failures(report(settings, [*good[:8], row(False), row(False)]), settings)
    assert gate_failures(report(settings, [*good, row(False, ["leak"])]), settings)
    assert not gate_failures(report(settings, [*good, row(False, known_gap="why")]), settings)
    assert gate_failures(report(settings, []), settings)


def test_gate_rejects_results_from_before_the_last_change(settings):
    stale = {"fingerprint": "old", "results": [row()]}
    assert "stale" in gate_failures(stale, settings)[0]
    other = settings.model_copy(update={"primary_model": "claude-sonnet-5-5"})
    assert fingerprint(other) != fingerprint(settings)
