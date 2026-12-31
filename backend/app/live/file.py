"""What live data is kept between runs: <DATA_DIR>/live.json (gitignored).

It holds the access tokens too. A token can only read, and only together with the keys in plaid.json,
but treat the file like your statements. Losing it means signing in to each bank again, and on Plaid's
Trial plan each new sign-in uses up one of your 10 logins for good.
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.live.plaid import Environment
from app.models import Account, BalanceSnapshot, Holding, RetirementContribution, Transaction

FILENAME = "live.json"

Kind = Literal["bank", "investments"]

# What LiveAccount.use_as can be besides the id of an account from your statements.
NEW = "new"
SKIP = "skip"


class LiveAccount(Account):
    """An account as Plaid lists it. id is Plaid's."""

    # The last digits of the account number.
    mask: str | None = None
    # The statement account it continues, NEW, SKIP, or None until you choose. Only the first two count.
    use_as: str | None = None


class Connection(BaseModel):
    """One sign-in at one bank. Transactions, balances and holdings carry Plaid's account ids."""

    id: str
    institution: str
    kind: Kind
    environment: Environment
    access_token: str
    # Where /transactions/sync left off.
    cursor: str | None = None
    # False while Plaid is still fetching the older transactions.
    history_ready: bool = False
    last_sync: datetime | None = None
    error: str | None = None
    needs_login: bool = False
    # A bank connection whose login also lists investment accounts, which it can't read as they are.
    lists_investments: bool = False
    accounts: list[LiveAccount] = []
    transactions: list[Transaction] = []
    balances: list[BalanceSnapshot] = []
    holdings: list[Holding] = []
    # Paid into a workplace plan.
    contributions: list[RetirementContribution] = []


class PendingLink(BaseModel):
    """A sign-in page that was opened and is not finished yet."""

    id: str
    link_token: str
    kind: Kind
    environment: Environment
    created: datetime
    # Set when signing in again to a bank you already connected.
    connection_id: str | None = None


class LiveFile(BaseModel):
    connections: list[Connection] = []
    pending: list[PendingLink] = []
    # Real sign-ins ever made; the Trial plan counts removed ones too.
    logins_used: int = 0

    def connection(self, connection_id: str) -> Connection:
        found = next((c for c in self.connections if c.id == connection_id), None)
        if found is None:
            raise KeyError(connection_id)
        return found


def load(data_dir: Path) -> LiveFile:
    path = data_dir / FILENAME
    if not path.exists():
        return LiveFile()
    return LiveFile.model_validate_json(path.read_text(encoding="utf-8"))


def save(live: LiveFile, data_dir: Path) -> None:
    """Written to a second file first, so a crash halfway can't lose the tokens."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / FILENAME
    draft = path.with_suffix(".tmp.json")
    draft.write_text(live.model_dump_json(indent=1), encoding="utf-8")
    os.replace(draft, path)
