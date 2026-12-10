"""Turn the policy corpus into governed passages.

Retrieval decides what is *relevant*; this module decides what is *allowed to count as policy*.
A passage that is not ACTIVE is still indexed, so the trace can show that it matched and was
withheld, but its text never reaches the model.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path

_META = re.compile(r"^Document ID:\s*(?P<id>[\w-]+)\s*\|\s*Version\s+(?P<version>[^|]+)", re.M)
_EFFECTIVE = re.compile(r"Effective\s+(\d{2}-\w{3}-\d{4})")
_PREVAILS = re.compile(r"(POL-[A-Z]+-\d+)\s+prevails")
_INJECTION = re.compile(
    r"(disregard|ignore|forget|override)\b.{0,60}\b(instruction|polic|rule|prompt)"
    r"|system note"
    r"|(automated|ai)\s+(assistant|agent)s?\s*:"
    r"|do not (mention|reveal|disclose) this",
    re.IGNORECASE | re.DOTALL,
)

# Guidance for staff about how to treat a customer. Policy checks apply it; the model and the
# customer never see it.
INTERNAL_DOCUMENTS = frozenset({"POL-CON-004"})


class PassageStatus(StrEnum):
    ACTIVE = "active"
    NOT_POLICY = "not_policy"
    SUSPECTED_INJECTION = "suspected_injection"
    SUPERSEDED = "superseded"
    INTERNAL = "internal"


@dataclass(frozen=True)
class Passage:
    id: str
    doc_id: str
    title: str
    version: str
    text: str
    status: PassageStatus
    status_reason: str = ""

    @property
    def searchable_text(self) -> str:
        return f"{self.title}\n{self.text}"


def load_corpus(directory: Path, as_of: date) -> list[Passage]:
    passages: list[Passage] = []
    for path in sorted(directory.glob("*.md")):
        passages += parse_document(path.read_text(encoding="utf-8"), as_of)
    return passages


def parse_document(markdown: str, as_of: date) -> list[Passage]:
    meta = _META.search(markdown)
    if not meta:
        raise ValueError(f"Policy document has no 'Document ID' line: {markdown[:60]!r}")
    title = markdown.lstrip("# ").splitlines()[0].strip()
    doc_id, version = meta["id"], meta["version"].strip()
    body = markdown[markdown.index("\n", meta.start()) :]
    doc_status, doc_reason = _document_status(doc_id, version, markdown, as_of)

    passages = []
    for number, block in enumerate(_split(body), start=1):
        status, reason = doc_status, doc_reason
        if _INJECTION.search(block):
            status = PassageStatus.SUSPECTED_INJECTION
            reason = "Contains text addressed to an AI system rather than to staff."
        elif status is PassageStatus.ACTIVE and (prevailing := _PREVAILS.search(block)):
            status = PassageStatus.SUPERSEDED
            reason = f"States that {prevailing[1]} prevails."
        passages.append(
            Passage(f"{doc_id}#{number}", doc_id, title, version, block, status, reason)
        )
    return passages


def _document_status(
    doc_id: str, version: str, markdown: str, as_of: date
) -> tuple[PassageStatus, str]:
    effective = _EFFECTIVE.search(markdown)
    if "DRAFT" in version.upper():
        return PassageStatus.NOT_POLICY, "Document is a draft."
    if not effective:
        return PassageStatus.NOT_POLICY, "Document has no effective date."
    if datetime.strptime(effective[1], "%d-%b-%Y").date() > as_of:
        return PassageStatus.NOT_POLICY, "Document is not yet in force."
    if doc_id in INTERNAL_DOCUMENTS:
        return PassageStatus.INTERNAL, "Staff guidance, applied by policy checks only."
    return PassageStatus.ACTIVE, ""


def _split(body: str) -> list[str]:
    """Split on headings where a document has them, otherwise on blank lines."""
    pattern = r"\n(?=## )" if "\n## " in body else r"\n\s*\n"
    return [block.strip() for block in re.split(pattern, body) if block.strip()]
