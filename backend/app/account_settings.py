"""Local, per-user account settings: <DATA_DIR>/accounts.json (gitignored).

Real account ids never belong in code, so anything specific to the user's
accounts lives here. Example:

    {
      "merge": {"bank-cc-1111": "bank-cc-2222"},
      "names": {"bank-cc-2222": "My Travel Card"},
      "folders": {"chase": ["Cards/Chase"]}
    }

merge: an account that continues under a new id (a card replaced or converted
to a new number). Its balances and transactions move to the new id, so net
worth does not keep counting the old card's last balance.

names: display name for an account, for statements that print no product
name or a confusing one.

folders: where each parser's statements are, relative to FINANCES_DIR. A
parser not listed here reads FINANCES_DIR/<parser name>/.
"""

import json
from pathlib import Path

from pydantic import BaseModel

from app.models import FinanceData

FILENAME = "accounts.json"


class AccountSettings(BaseModel):
    merge: dict[str, str] = {}
    names: dict[str, str] = {}
    folders: dict[str, list[str]] = {}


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
    data = _merge(data, settings)
    if settings.names:
        data.accounts = [
            a.model_copy(update={"name": settings.names[a.id]}) if a.id in settings.names else a
            for a in data.accounts
        ]
    return data


def _merge(data: FinanceData, settings: AccountSettings) -> FinanceData:
    if not settings.merge:
        return data
    ids = {a.id for a in data.accounts}
    remap = {old: _final_id(old, settings.merge) for old in settings.merge}
    remap = {old: new for old, new in remap.items() if new in ids}  # only merge into accounts that exist
    return FinanceData(
        accounts=[a for a in data.accounts if a.id not in remap],
        balances=[b.model_copy(update={"account_id": remap.get(b.account_id, b.account_id)}) for b in data.balances],
        transactions=[
            t.model_copy(update={"account_id": remap.get(t.account_id, t.account_id)}) for t in data.transactions
        ],
    )
