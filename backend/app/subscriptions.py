"""Your list of subscriptions: <DATA_DIR>/subscriptions.json (gitignored).

    {
      "subscriptions": [
        {"name": "Sample Streaming", "match": "SAMPLE STREAMING"},
        {"name": "Sample Phone", "match": "^SAMPLE PHONE", "every": "year"},
        {"name": "Sample Cinema Pass", "match": "SAMPLE CINEMA", "min": 20},
        {"name": "Card annual fee", "match": "ANNUAL FEE", "every": "year", "account": "bank-card-0000"},
        {"name": "Sample Music", "match": "SAMPLE MUSIC", "ended": true},
        {"name": "Sample Club", "match": "SAMPLE CLUB", "every": "year", "share": 20,
         "payments": [{"date": "2030-05-01", "amount": 20}]}
      ]
    }

match works like a categorization rule (see app.categorize.settings). Optional:
every ("month" or "year"), account (an account id), min (skip smaller charges
from the same merchant), ended (true once you cancel; otherwise it is worked
out from missing charges), share (the most of each charge that is yours, in
dollars, when you split it), payments (ones no statement shows, such as paying
a friend back; they count here only, not as spending).
"""

import json
import re
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import Transaction

FILENAME = "subscriptions.json"


class Payment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    amount: float = Field(gt=0)


class Subscription(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled option should not be ignored

    name: str
    match: str
    every: Literal["month", "year"] = "month"
    account: str | None = None
    min: float = 0.0
    ended: bool = False
    share: float | None = Field(None, gt=0)
    payments: list[Payment] = []

    @field_validator("match")
    @classmethod
    def _regex(cls, value: str) -> str:
        re.compile(value)
        return value

    @cached_property
    def pattern(self) -> re.Pattern:
        return re.compile(self.match, re.I)

    def is_charge(self, t: Transaction) -> bool:
        if t.amount >= 0 or -t.amount < self.min or (self.account and t.account_id != self.account):
            return False
        return bool(self.pattern.search(t.description) or self.pattern.search("".join(t.description.split())))


def load(data_dir: Path) -> list[Subscription]:
    path = data_dir / FILENAME
    if not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [Subscription.model_validate(s) for s in raw["subscriptions"]]
