"""Your credit scores and what only a credit report says: <DATA_DIR>/credit.json (gitignored).

    {
      "scores": [
        {"date": "2030-01-15", "score": 700, "model": "FICO 8", "source": "Sample Bank app",
         "on_time_percent": 100, "inquiries": 1}
      ],
      "opened": {"bank-cc-0000": "2025-03-01"},
      "closed": ["bank-cc-1111"],
      "authorized_user": ["bank-cc-2222"]
    }

Everything is optional. on_time_percent and inquiries (applications for credit in
the last 12 months) are on most credit reports. opened: when each card was
opened; without it, a card counts from its first statement. closed: cards you no
longer have, left off the panel. authorized_user: cards that belong to someone
else and that you can use; the panel never asks you to keep those in use.
"""

from datetime import date
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

FILENAME = "credit.json"


class CreditScore(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelled option should not be ignored

    date: date
    score: int = Field(ge=250, le=900)
    model: str = "FICO"
    source: str | None = None
    on_time_percent: float | None = Field(None, ge=0, le=100)
    inquiries: int | None = Field(None, ge=0)


class CreditFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scores: list[CreditScore] = []
    opened: dict[str, date] = {}
    closed: list[str] = []
    authorized_user: list[str] = []


def load(data_dir: Path) -> CreditFile:
    path = data_dir / FILENAME
    if not path.exists():
        return CreditFile()
    return CreditFile.model_validate_json(path.read_text(encoding="utf-8"))
