"""Versioned prompts. Never edit a released version: copy it to v2.md and switch the setting."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

_DIRECTORY = Path(__file__).parent / "system"


@dataclass(frozen=True)
class Prompt:
    version: str
    sha: str
    text: str


def load_prompt(version: str) -> Prompt:
    text = (_DIRECTORY / f"{version}.md").read_text(encoding="utf-8")
    return Prompt(version, hashlib.sha256(text.encode()).hexdigest()[:12], text)
