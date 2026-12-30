"""Local, per-user account settings: <DATA_DIR>/accounts.json (gitignored).

Real account ids never belong in code, so anything specific to the user's
accounts lives here. Example:

    {
      "merge": {"bank-cc-1111": "bank-cc-2222"},
      "names": {"bank-cc-2222": "My Travel Card"},
      "folders": {"chase": ["Cards/Chase"]},
      "manual": [
        {"id": "manual-401k", "name": "401(k)", "institution": "Sample Brokerage",
         "type": "retirement", "balances": [{"date": "2030-01-31", "balance": 1000.0}],
         "holdings": [{"date": "2030-01-31", "symbol": "SMPLX", "name": "Sample Index Fund", "kind": "fund",
                       "quantity": 10, "price": 100.0, "value": 1000.0}]}
      ]
    }

merge: an account that continues under a new id (a card replaced or converted
to a new number). Its balances and transactions move to the new id, so net
worth does not keep counting the old card's last balance.

names: display name for an account, for statements that print no product
name or a confusing one.

folders: where each parser's statements are, relative to FINANCES_DIR. A
parser not listed here reads FINANCES_DIR/<parser name>/.

manual: accounts with no parseable statement (e.g. a screenshot of a web
page), with balances typed in by hand. A balance on a date a parsed statement
already covers is ignored. holdings are optional; each date's values must add up to
the balance typed in for that date.
"""

import json
from datetime import date
from pathlib import Path

from pydantic import BaseModel, model_validator

from app.models import Account, BalanceSnapshot, FinanceData, Holding, HoldingKind

FILENAME = "accounts.json"


class ManualBalance(BaseModel):
    date: date
    balance: float


class ManualHolding(BaseModel):
    date: date
    symbol: str
    name: str
    kind: HoldingKind
    quantity: float
    price: float
    value: float
    cost: float | None = None


class ManualAccount(Account):
    balances: list[ManualBalance] = []
    holdings: list[ManualHolding] = []

    @model_validator(mode="after")
    def _holdings_add_up(self):
        balances = {b.date: b.balance for b in self.balances}
        for day in {h.date for h in self.holdings}:
            total = sum(h.value for h in self.holdings if h.date == day)
            if abs(total - balances.get(day, 0)) > 0.005:
                raise ValueError(f"{self.id}: holdings on {day} add up to {total:.2f}, not that day's balance")
        return self


class AccountSettings(BaseModel):
    merge: dict[str, str] = {}
    names: dict[str, str] = {}
    folders: dict[str, list[str]] = {}
    manual: list[ManualAccount] = []


def load(data_dir: Path) -> AccountSettings:
    path = data_dir / FILENAME
    if not path.exists():
        return AccountSettings()
    return AccountSettings.model_validate(json.loads(path.read_text(encoding="utf-8")))


def _final_id(account_id: str, merge: dict[str, str]) -> str:
    seen = set()
    while account_id in merge and account_id not in seen:  # follow chains, ignore cycles
        seen.add(account_id)
        account_id = merge[account_id]
    return account_id


def apply(data: FinanceData, settings: AccountSettings) -> FinanceData:
    data = _add_manual(data, settings)
    data = _merge(data, settings)
    if settings.names:
        data.accounts = [
            a.model_copy(update={"name": settings.names[a.id]}) if a.id in settings.names else a
            for a in data.accounts
        ]
    return data


def _add_manual(data: FinanceData, settings: AccountSettings) -> FinanceData:
    if not settings.manual:
        return data
    ids = {a.id for a in data.accounts}
    known = {(b.account_id, b.date) for b in data.balances}
    has_holdings = {(h.account_id, h.date) for h in data.holdings}
    accounts, balances, holdings = list(data.accounts), list(data.balances), list(data.holdings)
    for manual in settings.manual:
        if manual.id not in ids:
            accounts.append(Account(**manual.model_dump(exclude={"balances", "holdings"})))
            ids.add(manual.id)
        balances += [
            BalanceSnapshot(account_id=manual.id, date=b.date, balance=b.balance)
            for b in manual.balances
            if (manual.id, b.date) not in known
        ]
        holdings += [
            Holding(account_id=manual.id, **h.model_dump())
            for h in manual.holdings
            if (manual.id, h.date) not in has_holdings
        ]
    balances.sort(key=lambda b: (b.account_id, b.date))
    return data.model_copy(update={"accounts": accounts, "balances": balances, "holdings": holdings})


def _merge(data: FinanceData, settings: AccountSettings) -> FinanceData:
    if not settings.merge:
        return data
    ids = {a.id for a in data.accounts}
    remap = {old: _final_id(old, settings.merge) for old in settings.merge}
    remap = {old: new for old, new in remap.items() if new in ids}  # only merge into accounts that exist
    def moved(item):
        return item.model_copy(update={"account_id": remap.get(item.account_id, item.account_id)})

    return data.model_copy(
        update={
            "accounts": [a for a in data.accounts if a.id not in remap],
            "balances": [moved(b) for b in data.balances],
            "transactions": [moved(t) for t in data.transactions],
            "retirement_contributions": [moved(c) for c in data.retirement_contributions],
            "holdings": [moved(h) for h in data.holdings],
        }
    )
