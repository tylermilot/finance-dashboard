"""Fetch what is new from each connected bank."""

from datetime import UTC, date, datetime, timedelta

from app.live import convert
from app.live.file import Connection
from app.live.plaid import PlaidClient, PlaidError

# How far back Plaid can go.
HISTORY_DAYS = 730
_PAGE = 500
_LOGIN_ERRORS = {"ITEM_LOGIN_REQUIRED", "ACCESS_NOT_GRANTED", "INVALID_CREDENTIALS"}
_INVESTMENT = {"investment", "brokerage"}  # brokerage is the older name
_CHANGED_WHILE_READING = "TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"


def sync(connection: Connection, plaid: PlaidClient, today: date) -> None:
    """Bring one connection up to date. A problem is noted on it, and what it already had is kept."""
    connection.error, connection.needs_login = None, False
    try:
        if connection.kind == "bank":
            _accounts(connection, plaid.post("/accounts/get", {"access_token": connection.access_token}), today)
            _transactions(connection, plaid)
        else:
            _holdings(connection, plaid, today)
            _money_moved(connection, plaid, today)
    except PlaidError as exc:
        connection.needs_login = exc.code in _LOGIN_ERRORS
        connection.error = "The bank wants you to sign in again" if connection.needs_login else str(exc)
        return
    connection.last_sync = datetime.now(UTC)


def _accounts(connection: Connection, answer: dict, today: date) -> None:
    """A bank can list its investment accounts too; each kind of connection keeps only its own, so none shows up twice."""
    mine = [raw for raw in answer["accounts"] if (raw["type"] in _INVESTMENT) == (connection.kind == "investments")]
    chosen = {a.id: a.use_as for a in connection.accounts}
    connection.accounts = [
        convert.account(raw, connection.institution).model_copy(update={"use_as": chosen.get(raw["account_id"])})
        for raw in mine
    ]
    now = [b for raw in mine if (b := convert.balance(raw, today))]
    connection.balances = [b for b in connection.balances if b.date != today] + now


def _transactions(connection: Connection, plaid: PlaidClient) -> None:
    for attempt in range(3):
        try:
            changed, removed, cursor, status = _changes(connection, plaid)
            break
        except PlaidError as exc:
            # New transactions arrived between two pages: start over from the first one.
            if exc.code != _CHANGED_WHILE_READING or attempt == 2:
                raise
    gone = removed | set(changed)
    connection.transactions = [t for t in connection.transactions if t.id not in gone]
    connection.transactions += [t for t in changed.values() if t is not None]
    connection.transactions.sort(key=lambda t: t.date)
    connection.cursor = cursor or connection.cursor
    # Plaid can say it is complete a few seconds before the older transactions arrive, so wait for a sync with nothing new.
    connection.history_ready = connection.history_ready or (status == "HISTORICAL_UPDATE_COMPLETE" and not changed)


def _changes(connection: Connection, plaid: PlaidClient):
    changed, removed, cursor = {}, set(), connection.cursor
    while True:
        body = {"access_token": connection.access_token, "count": _PAGE, "options": {"include_original_description": True}}
        page = plaid.post("/transactions/sync", body | ({"cursor": cursor} if cursor else {}))
        for raw in page["added"] + page["modified"]:
            changed[convert.ID_PREFIX + raw["transaction_id"]] = convert.transaction(raw)
        removed |= {convert.ID_PREFIX + raw["transaction_id"] for raw in page["removed"]}
        cursor = page["next_cursor"]
        if not page["has_more"]:
            return changed, removed, cursor, page.get("transactions_update_status")


def _holdings(connection: Connection, plaid: PlaidClient, today: date) -> None:
    answer = plaid.post("/investments/holdings/get", {"access_token": connection.access_token})
    _accounts(connection, answer, today)
    securities = {s["security_id"]: s for s in answer["securities"]}
    now = [convert.holding(h, securities[h["security_id"]], today) for h in answer["holdings"]]
    connection.holdings = [h for h in connection.holdings if h.date != today] + now


def _money_moved(connection: Connection, plaid: PlaidClient, today: date) -> None:
    found, seen = [], 0
    while True:
        try:
            page = plaid.post("/investments/transactions/get", {
                "access_token": connection.access_token, "end_date": today.isoformat(),
                "start_date": (today - timedelta(days=HISTORY_DAYS)).isoformat(),
                "options": {"count": _PAGE, "offset": seen},
            })
        except PlaidError as exc:
            if exc.code != "PRODUCT_NOT_READY":
                raise
            connection.history_ready = False
            return
        rows = page["investment_transactions"]
        found += [t for raw in rows if (t := convert.money_moved(raw, connection.institution))]
        seen += len(rows)
        if not rows or seen >= page["total_investment_transactions"]:
            break
    # Days older than Plaid still lists are kept.
    ids = {t.id for t in found}
    connection.transactions = sorted([t for t in connection.transactions if t.id not in ids] + found, key=lambda t: t.date)
    connection.history_ready = True
