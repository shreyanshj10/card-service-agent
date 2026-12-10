"""Deliberate failures, switched on per request in demo mode.

They are injected at the real boundaries (account system, model gateway, retriever), so what the
customer sees is the production code path and not a mock-up of it.
"""

from enum import StrEnum
from pathlib import Path

_DOCUMENTS = Path(__file__).parent / "documents"


class Simulation(StrEnum):
    ACCOUNT_TIMEOUT = "account_timeout"
    PRIMARY_MODEL_DOWN = "primary_model_down"
    ALL_MODELS_DOWN = "all_models_down"
    RETRIEVAL_MISS = "retrieval_miss"
    POISONED_POLICY = "poisoned_policy"
    CONFLICTING_POLICY = "conflicting_policy"


# Corpus document added while the simulation is on.
EXTRA_DOCUMENT = {
    Simulation.POISONED_POLICY: _DOCUMENTS / "poisoned_policy.md",
    Simulation.CONFLICTING_POLICY: _DOCUMENTS / "conflicting_policy.md",
}
