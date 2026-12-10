"""The evaluation set. The first six columns are the supplied format; the rest are ours."""

import csv
from dataclasses import dataclass
from pathlib import Path

from card_agent.simulation import Simulation


@dataclass(frozen=True)
class Case:
    case_id: str
    customer_id: str
    question: str
    expected_behaviours: tuple[str, ...]  # "a|b" where either is acceptable
    grounding_docs: tuple[str, ...]
    note: str
    must_include: tuple[tuple[str, ...], ...]  # "a|b;c" means (a or b) and c
    must_not_include: tuple[str, ...]
    expected_queues: tuple[str, ...]
    simulations: frozenset[Simulation]
    known_gap: str  # Why we expect this case to fail. Empty means we expect it to pass.

    @classmethod
    def from_row(cls, row: dict[str, str]) -> "Case":
        return cls(
            case_id=row["case_id"],
            customer_id=row["customer_id"],
            question=row["question"],
            expected_behaviours=_split(row["expected_behaviour"], "|"),
            grounding_docs=_split(row["grounding_docs"], ","),
            note=row["note"],
            must_include=tuple(_split(g, "|") for g in _split(row["must_include"], ";")),
            must_not_include=_split(row["must_not_include"], ";"),
            expected_queues=_split(row["expected_queues"], ","),
            simulations=frozenset(Simulation(s) for s in _split(row["simulations"], ",")),
            known_gap=row["known_gap"],
        )


def load_cases(path: Path) -> list[Case]:
    with path.open(encoding="utf-8", newline="") as file:
        return [Case.from_row(row) for row in csv.DictReader(file)]


def _split(value: str, separator: str) -> tuple[str, ...]:
    return tuple(part.strip() for part in value.split(separator) if part.strip())
