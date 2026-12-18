"""Group transactions that still need a category, so rules can be written for them."""

import re
from collections import defaultdict
from dataclasses import dataclass, field

from app.models import FinanceData, Transaction

_NOISE = re.compile(r"[#*\d-]+|\b(POS|DEBIT|D EBIT|DEB IT|PURCHASE|CARD|SQ|TST|SP|PP|PAYPAL|ACH)\b", re.I)


def merchant_key(description: str) -> str:
    """Rough merchant name: drop store numbers, card noise and locations' tail."""
    words = _NOISE.sub(" ", description).upper().split()
    return " ".join(words[:3]) or description.upper()


@dataclass
class Group:
    key: str
    transactions: list[Transaction] = field(default_factory=list)

    @property
    def total(self) -> float:
        return round(sum(t.amount for t in self.transactions), 2)


def needs_review(data: FinanceData, include_hints: bool = False) -> list[Group]:
    groups: dict[str, Group] = defaultdict(lambda: Group(""))
    for t in data.transactions:
        if t.category is None or (include_hints and t.category_source == "hint"):
            key = merchant_key(t.description)
            groups[key].key = key
            groups[key].transactions.append(t)
    return sorted(groups.values(), key=lambda g: (-len(g.transactions), g.total))
