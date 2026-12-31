import hashlib
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Protocol

from app.models import FinanceData


class StatementParseError(ValueError):
    """The file does not look like the statement this parser expects."""


@dataclass
class ParseResult:
    data: FinanceData
    warnings: list[str] = field(default_factory=list)


class StatementParser(Protocol):
    """One parser per institution / statement format.

    Statements are read from FINANCES_DIR/<name>/ unless data/accounts.json
    "folders" points the parser somewhere else (see app.account_settings).
    """

    name: str
    patterns: tuple[str, ...]

    def parse(self, path: Path) -> ParseResult: ...

    # Optional: `statements_overlap = True` when files can cover the same days (say, a month and
    # the whole year). Ingest then keeps each balance date and transaction id once, so ids must
    # come from the entry itself, not from its place in the file.


def transaction_id(account_id: str, day: date, description: str, amount: float, seq: int) -> str:
    """Stable id so re-running ingest gives the same ids (needed to keep manual categories)."""
    raw = f"{account_id}|{day.isoformat()}|{description}|{amount:.2f}|{seq}"
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


# "Credit Limit $8,000", "Credit Access Line $8,000"; not the cash advance limit or what is left of it.
_CREDIT_LIMIT = re.compile(r"(?<!Advance )(?<!Available )Credit ?(?:Limit|Access Line)\s*\$ ?([\d,]+(?:\.\d\d)?)", re.I)


def credit_limit(text: str) -> float | None:
    """The card's limit as printed on its statement, or None."""
    m = _CREDIT_LIMIT.search(text)
    return parse_money(m[1]) or None if m else None


def parse_money(token: str) -> float:
    """'1,234.56' -> 1234.56; trailing or leading '-' means negative."""
    token = token.strip()
    negative = token.endswith("-") or token.startswith("-")
    value = float(token.strip("-").replace(",", ""))
    return -value if negative else value
