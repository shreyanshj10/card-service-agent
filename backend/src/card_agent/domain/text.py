"""Number, date and text normalisation used by the checks and the citation verifier."""

import calendar
import re
from datetime import date

_NUMBER = re.compile(
    r"(?<![A-Za-z0-9_.])(?<![A-Za-z]-)(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|crores?|k\b)?",
    re.IGNORECASE,
)
_SCALE = {"lakh": 1e5, "lac": 1e5, "crore": 1e7, "k": 1e3}


def numbers_in(text: str) -> set[float]:
    """Every number in the text, so that '3 lakh', '3,00,000' and '300000' compare equal."""
    found = set()
    for digits, unit in _NUMBER.findall(text):
        value = float(digits.replace(",", ""))
        found.add(round(value * _SCALE.get(unit.lower().rstrip("s"), 1), 4))
    return found


def normalise(text: str) -> str:
    """Fold case, whitespace, table pipes and typographic quotes for verbatim comparison."""
    text = text.translate(
        str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "—": "-", "–": "-"})
    )
    return re.sub(r"[\s|*]+", " ", text).strip().casefold()


def inr(amount: float) -> str:
    """Format rupees with Indian digit grouping: 120000 -> ₹1,20,000."""
    digits = str(round(amount))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return "₹" + ",".join([*groups, tail])


def long_date(value: date) -> str:
    return f"{value.day} {value:%B %Y}"


def add_months(value: date, months: int) -> date:
    index = value.month - 1 + months
    year, month = value.year + index // 12, index % 12 + 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))
