"""The credit panel, and typing in what only you can look up: your scores and when cards were opened."""

from datetime import date
from threading import Lock

from fastapi import APIRouter, Depends, HTTPException

from app import credit_file
from app.api.deps import data_source, from_dashboard
from app.config import load_settings
from app.credit_file import CreditScore
from app.live import merge
from app.models import AccountType
from app.services.credit import Credit, compute_credit, score_range
from app.sources import DataSource

router = APIRouter(prefix="/api/credit", tags=["credit"])
changes = APIRouter(dependencies=[Depends(from_dashboard)])

_EARLIEST = date(1950, 1, 1)
# One change at a time, or two at once could lose one.
_lock = Lock()


@router.get("", response_model=Credit)
def get_credit(source: DataSource = Depends(data_source)) -> Credit:
    return compute_credit(source)


def _check_day(day: date) -> None:
    if not _EARLIEST <= day <= date.today():
        raise HTTPException(422, "The date can't be in the future or before 1950")


@changes.post("/scores", status_code=204)
def add_score(score: CreditScore) -> None:
    """Replaces a score of the same kind from the same day."""
    _check_day(score.date)
    low, high = score_range(score.model)
    if not low <= score.score <= high:
        raise HTTPException(422, f"A {score.model} score is between {low} and {high}")
    data_dir = load_settings().data_dir
    with _lock:
        file = credit_file.load(data_dir)
        kept = [s for s in file.scores if (s.date, s.model) != (score.date, score.model)]
        file.scores = sorted([*kept, score], key=lambda s: s.date)
        credit_file.save(file, data_dir)


@changes.delete("/scores/{day}", status_code=204)
def remove_score(day: date, model: str) -> None:
    data_dir = load_settings().data_dir
    with _lock:
        file = credit_file.load(data_dir)
        kept = [s for s in file.scores if (s.date, s.model) != (day, model)]
        if len(kept) == len(file.scores):
            raise HTTPException(404, "no such score")
        file.scores = kept
        credit_file.save(file, data_dir)


@changes.post("/opened", status_code=204)
def set_opened(opened: dict[str, date | None]) -> None:
    """Card id to the day it was opened; null forgets it. Cards left out keep theirs."""
    data_dir = load_settings().data_dir
    data = merge.load(data_dir)
    names = {a.id: a.name for a in data.accounts if a.type is AccountType.CREDIT_CARD}
    if not opened.keys() <= names.keys():
        raise HTTPException(422, "no such card")
    for card, day in opened.items():
        if day is None:
            continue
        _check_day(day)
        first = min((t.date for t in data.transactions if t.account_id == card), default=day)
        if first < day:
            raise HTTPException(422, f"{names[card]} was already in use on {first:%b} {first.day}, {first.year}, so it was opened before that")
    with _lock:
        file = credit_file.load(data_dir)
        file.opened = {card: day for card, day in (file.opened | opened).items() if day}
        credit_file.save(file, data_dir)


router.include_router(changes)
