"""Net worth: latest balance of every account, grouped by account type."""

from datetime import date

from pydantic import BaseModel

from app.models import AccountType, BalanceSnapshot
from app.sources.base import DataSource

GROUP_LABELS: dict[AccountType, str] = {
    AccountType.CHECKING: "Checking",
    AccountType.SAVINGS: "Savings",
    AccountType.BROKERAGE: "Brokerage",
    AccountType.RETIREMENT: "Retirement",
    AccountType.CRYPTO: "Crypto",
    AccountType.CREDIT_CARD: "Credit Cards",
    AccountType.LOAN: "Loans",
}


class AccountBalance(BaseModel):
    id: str
    name: str
    institution: str
    balance: float
    as_of: date


class NetWorthGroup(BaseModel):
    type: AccountType
    label: str
    is_liability: bool
    total: float
    accounts: list[AccountBalance]


class NetWorth(BaseModel):
    as_of: date | None
    net_worth: float
    total_assets: float
    total_liabilities: float
    groups: list[NetWorthGroup]


def _latest_by_account(balances: list[BalanceSnapshot]) -> dict[str, BalanceSnapshot]:
    latest: dict[str, BalanceSnapshot] = {}
    for snap in balances:
        current = latest.get(snap.account_id)
        if current is None or snap.date > current.date:
            latest[snap.account_id] = snap
    return latest


def compute_net_worth(source: DataSource) -> NetWorth:
    latest = _latest_by_account(source.balances())
    groups: dict[AccountType, NetWorthGroup] = {}

    for account in source.accounts():
        snap = latest.get(account.id)
        if snap is None or (account.type is AccountType.LOAN and snap.balance == 0):  # a paid-off loan is gone
            continue
        group = groups.setdefault(
            account.type,
            NetWorthGroup(
                type=account.type,
                label=GROUP_LABELS[account.type],
                is_liability=account.is_liability,
                total=0.0,
                accounts=[],
            ),
        )
        group.accounts.append(
            AccountBalance(
                id=account.id,
                name=account.name,
                institution=account.institution,
                balance=round(snap.balance, 2),
                as_of=snap.date,
            )
        )
        group.total = round(group.total + snap.balance, 2)

    ordered = [groups[t] for t in GROUP_LABELS if t in groups]
    assets = round(sum(g.total for g in ordered if not g.is_liability), 2)
    liabilities = round(sum(g.total for g in ordered if g.is_liability), 2)
    return NetWorth(
        as_of=max((s.date for s in latest.values()), default=None),
        net_worth=round(assets - liabilities, 2),
        total_assets=assets,
        total_liabilities=liabilities,
        groups=ordered,
    )
