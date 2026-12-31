"""Your loans: <DATA_DIR>/loans.json (gitignored). Credit cards don't go here.

    {
      "loans": [
        {"id": "loan-car", "name": "Car loan", "lender": "Sample Bank", "match": "SAMPLE AUTO LOAN",
         "original": 20000, "rate": 5.9, "payment": 380,
         "balances": [{"date": "2030-01-31", "balance": 12000}]}
      ]
    }

match finds the payments on your bank statements; it works like a categorization
rule (see app.categorize.settings). balances: what you owed on each date you
looked it up, 0 once it is paid off; the newest one counts as debt in net worth.
Optional: original (the amount borrowed), rate (yearly interest, in percent) and
payment (a month).
"""

import json
import re
from datetime import date
from functools import cached_property
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import Account, AccountType, BalanceSnapshot, Transaction

FILENAME = "loans.json"


class LoanBalance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    balance: float = Field(ge=0)


class Loan(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled option should not be ignored

    id: str
    name: str
    lender: str
    match: str | None = None
    original: float | None = Field(None, gt=0)
    rate: float | None = Field(None, ge=0)
    payment: float | None = Field(None, gt=0)
    balances: list[LoanBalance] = []

    @field_validator("match")
    @classmethod
    def _regex(cls, value: str | None) -> str | None:
        re.compile(value or "")
        return value

    @cached_property
    def _pattern(self) -> re.Pattern | None:
        return re.compile(self.match, re.I) if self.match else None

    def is_payment(self, t: Transaction) -> bool:
        if t.amount >= 0 or self._pattern is None:
            return False
        return bool(self._pattern.search(t.description) or self._pattern.search("".join(t.description.split())))

    @property
    def account(self) -> Account:
        return Account(id=self.id, name=self.name, institution=self.lender, type=AccountType.LOAN)

    @property
    def snapshots(self) -> list[BalanceSnapshot]:
        return [BalanceSnapshot(account_id=self.id, date=b.date, balance=b.balance) for b in self.balances]


def load(data_dir: Path) -> list[Loan]:
    path = data_dir / FILENAME
    if not path.exists():
        return []
    return [Loan.model_validate(loan) for loan in json.loads(path.read_text(encoding="utf-8"))["loans"]]
