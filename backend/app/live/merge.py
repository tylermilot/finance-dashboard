"""Join live data with what came from your statements.

Statements win: for each account, live data only adds the days after its newest statement. So nothing
counts twice, and a new statement quietly replaces the live days it covers. An account counts only once
it is matched to a statement account or added as a new one. Plaid's made-up sandbox banks never count.
"""

import re
from datetime import date, timedelta
from pathlib import Path

from app import categorize, store
from app.live import file, venmo
from app.live.file import NEW, SKIP, Connection, LiveAccount, LiveFile
from app.models import Account, AccountType, FinanceData, Holding, Transaction

# A purchase can post this long after the day a statement gives it.
_POSTING = timedelta(days=6)

_BANK = {AccountType.CHECKING, AccountType.SAVINGS}
_INVESTMENT = {AccountType.BROKERAGE, AccountType.RETIREMENT, AccountType.CRYPTO}


def account_id(live: LiveAccount) -> str | None:
    """The dashboard's id for a live account; None when it does not count."""
    if live.use_as in (None, SKIP):
        return None
    return f"live-{live.id}" if live.use_as == NEW else live.use_as


def covered_until(data: FinanceData) -> dict[str, date]:
    """The last day each account's statements cover; for one with no balances, its last transaction."""
    out: dict[str, date] = {}
    for t in data.transactions:
        out[t.account_id] = max(t.date, out.get(t.account_id, t.date))
    closing: dict[str, date] = {}
    for b in data.balances:
        closing[b.account_id] = max(b.date, closing.get(b.account_id, b.date))
    return out | closing


def _same_purchase(live: Transaction, listed: Transaction) -> bool:
    return (live.account_id == listed.account_id and abs(live.amount - listed.amount) < 0.005
            and timedelta(0) <= live.date - listed.date <= _POSTING)


def _without_repeats(new: list[Transaction], covered: list[Transaction], data: FinanceData) -> list[Transaction]:
    """Drop live transactions that are on a statement already, but are dated after it.

    Live data can date a purchase a few days later than the statement does. So a purchase on the statement that is
    missing from the live days it covers is looked for in the days after. covered: the live transactions of those days.
    """
    closed = {b.account_id for b in data.balances}
    since: dict[str, date] = {}
    for t in covered:
        since[t.account_id] = min(t.date, since.get(t.account_id, t.date))
    # With a closing balance, only where live data goes back far enough to tell that a purchase is missing.
    listed = [t for t in data.transactions if t.account_id not in closed or since.get(t.account_id, date.max) <= t.date]
    for t in sorted(covered, key=lambda t: t.date):
        same = next((s for s in listed if _same_purchase(t, s)), None)
        if same:
            listed.remove(same)
    out = []
    for t in new:
        same = next((s for s in listed if _same_purchase(t, s)), None)
        if same:
            listed.remove(same)
        else:
            out.append(t)
    return out


def _plain(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", symbol.upper())


def _as_on_statement(h: Holding, statement: dict[tuple[str, str], Holding]) -> Holding:
    """Statements name a fund better, and one name keeps its graph in one piece."""
    known = statement.get((h.account_id, _plain(h.symbol)))
    if known is None:
        return h
    income = known.yearly_income / known.quantity * h.quantity if known.quantity else 0.0
    return h.model_copy(update={"symbol": known.symbol, "name": known.name, "kind": known.kind, "yearly_income": round(income, 2)})


def merge(data: FinanceData, live: LiveFile) -> FinanceData:
    ids = {a.id: a for a in data.accounts}
    until = covered_until(data)
    paid_until: dict[str, date] = {}
    for p in data.retirement_contributions:
        paid_until[p.account_id] = max(p.date, paid_until.get(p.account_id, p.date))
    accounts = list(data.accounts)
    extra = {"balances": [], "transactions": [], "holdings": [], "contributions": []}
    covered = []
    wallets = set()  # ids of Venmo accounts
    for c in live.connections:
        if c.environment != "production":
            continue
        target = {}
        for a in c.accounts:
            name = account_id(a)
            if name is None or (a.use_as != NEW and name not in ids):
                continue
            target[a.id] = name
            if venmo.is_venmo(c.institution):
                wallets.add(name)
            if a.use_as == NEW:
                accounts.append(Account(id=name, name=a.name, institution=a.institution, type=a.type))
        for field, items in extra.items():
            for item in getattr(c, field):
                name = target.get(item.account_id)
                # A plan's contributions come from its own export, not from the statements with its balance.
                last = paid_until.get(name) or until.get(name) if field == "contributions" else until.get(name)
                if name and (last is None or item.date > last):
                    items.append(item.model_copy(update={"account_id": name}))
                elif name and field == "transactions":
                    covered.append(item.model_copy(update={"account_id": name}))
    extra["transactions"] = _without_repeats(extra["transactions"], covered, data)
    if wallets:
        mine = [venmo.as_on_statement(t) for t in extra["transactions"] if t.account_id in wallets]
        others = [t for t in extra["transactions"] if t.account_id not in wallets]
        listed = [t for t in data.transactions if t.account_id not in wallets]
        extra["transactions"] = others + venmo.without_paid_elsewhere(mine, listed + others)
    if len(accounts) == len(data.accounts) and not any(extra.values()):
        return data
    # In date order, so the newest statement's names are the ones kept.
    statement = {(h.account_id, _plain(h.symbol)): h for h in sorted(data.holdings, key=lambda h: h.date)}
    extra["holdings"] = [_as_on_statement(h, statement) for h in extra["holdings"]]
    return data.model_copy(update={
        "accounts": accounts,
        "balances": sorted(data.balances + extra["balances"], key=lambda b: (b.account_id, b.date)),
        "transactions": sorted(data.transactions + extra["transactions"], key=lambda t: (t.date, t.account_id)),
        "holdings": sorted(data.holdings + extra["holdings"], key=lambda h: (h.account_id, h.date)),
        "retirement_contributions": sorted(data.retirement_contributions + extra["contributions"], key=lambda c: c.date),
    })


def load(data_dir: Path) -> FinanceData:
    return merge(store.load(data_dir), file.load(data_dir))


def set_categories(data: FinanceData, live: LiveFile, data_dir: Path) -> FinanceData:
    """Categorize the live transactions that count, in place, by the same rules as statements.

    Returns statements and live data together, categorized.
    """
    merged = categorize.categorize(merge(data, live), categorize.load(data_dir))
    chosen = {t.id: t for t in merged.transactions}
    for c in live.connections:
        c.transactions = [
            t.model_copy(update={"category": chosen[t.id].category, "category_source": chosen[t.id].category_source})
            if t.id in chosen else t
            for t in c.transactions
        ]
    return merged


def _same_family(a: AccountType, b: AccountType) -> bool:
    return a is b or any(a in family and b in family for family in (_BANK, _INVESTMENT))


def _same_bank(a: str, b: str) -> bool:
    a, b = (re.sub(r"[^a-z]", "", name.lower()) for name in (a, b))
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def fits(live: LiveAccount, statement: Account) -> bool:
    return _same_family(live.type, statement.type)


def match_accounts(connection: Connection, data: FinanceData, live: LiveFile) -> None:
    """Match new live accounts to statement accounts by bank, kind and last four digits.

    Anything less certain waits for you to choose.
    """
    taken = {a.use_as for c in live.connections if c.environment == connection.environment for a in c.accounts}
    for a in connection.accounts:
        if a.use_as is not None or not a.mask or len(a.mask) < 4:
            continue
        found = [s for s in data.accounts if s.id.endswith("-" + a.mask[-4:]) and s.id not in taken
                 and fits(a, s) and _same_bank(a.institution, s.institution)]
        if len(found) == 1:
            a.use_as = found[0].id
            taken.add(found[0].id)
