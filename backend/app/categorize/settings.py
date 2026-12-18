"""Local categorization settings: <DATA_DIR>/categories.json (gitignored).

    {
      "rules": [
        {"match": "SAMPLE GROCERY", "category": "Take Home > Food > Groceries"},
        {"match": "^SAMPLE GYM", "category": "Take Home > Health > Gym", "direction": "out"},
        {"match": "TRANSFER TO SAVINGS", "category": "Transfer", "account": "bank-checking-0000"}
      ],
      "pay_items": [{"match": "^Sample Stock Plan$", "category": "Take Home > Savings"}],
      "assignments": {"<transaction id>": "Take Home > Shopping > Gifts"}
    }

match is a case-insensitive regular expression searched in the description
(or the paystub line's label), and also in the description with all spaces
removed, since some statements break words when text wraps ("Chec king"). Optional filters: account (an account id),
account_type, direction ("in" for money in, "out" for money out).
"""

import json
import re
from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, field_validator

from app.categorize import taxonomy
from app.models import AccountType

FILENAME = "categories.json"


class Rule(BaseModel):
    match: str
    category: str
    account: str | None = None
    account_type: AccountType | None = None
    direction: Literal["in", "out"] | None = None

    @field_validator("category")
    @classmethod
    def _known(cls, value: str) -> str:
        return taxonomy.validate(value)

    @field_validator("match")
    @classmethod
    def _regex(cls, value: str) -> str:
        re.compile(value)
        return value

    @cached_property
    def pattern(self) -> re.Pattern:
        return re.compile(self.match, re.I)

    def applies(self, description: str, amount: float, account_id: str, account_type: AccountType | None) -> bool:
        if self.account and self.account != account_id:
            return False
        if self.account_type and self.account_type != account_type:
            return False
        if self.direction == "in" and amount <= 0 or self.direction == "out" and amount >= 0:
            return False
        return bool(self.pattern.search(description) or self.pattern.search("".join(description.split())))


class CategorySettings(BaseModel):
    rules: list[Rule] = []
    pay_items: list[Rule] = []
    assignments: dict[str, str] = {}

    @field_validator("assignments")
    @classmethod
    def _known(cls, value: dict[str, str]) -> dict[str, str]:
        for category in value.values():
            taxonomy.validate(category)
        return value


def load(data_dir: Path) -> CategorySettings:
    path = data_dir / FILENAME
    if not path.exists():
        return CategorySettings()
    return CategorySettings.model_validate(json.loads(path.read_text(encoding="utf-8")))


def save(settings: CategorySettings, data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / FILENAME
    path.write_text(settings.model_dump_json(indent=2, exclude_defaults=True), encoding="utf-8")
    return path
