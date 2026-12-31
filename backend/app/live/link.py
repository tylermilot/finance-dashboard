"""Connect a bank on a page Plaid hosts, so your bank password never touches this app.

start() asks Plaid for a sign-in page to open in a new tab. finish() is then asked every few seconds
whether you are done. There is no server Plaid could call back, since this runs on your computer.
"""

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import uuid4

from app.live.file import Connection, Kind, LiveFile, PendingLink
from app.live.plaid import PlaidClient, PlaidError
from app.live.sync import HISTORY_DAYS

State = Literal["waiting", "done", "cancelled"]

# Plaid keeps a finished sign-in's result for six hours.
_KEPT = timedelta(hours=6)
# The page itself stops working after half an hour; one never finished by now was closed.
_GIVEN_UP = timedelta(hours=1)
_PRODUCT = {"bank": "transactions", "investments": "investments"}


def start(live: LiveFile, plaid: PlaidClient, kind: Kind | None = None, again: Connection | None = None) -> tuple[PendingLink, str]:
    """again: a connected bank to sign in to once more, which uses up no login. With another kind, it also asks
    your permission to read that kind, and the connection becomes that kind.
    """
    kind = kind or (again.kind if again else "bank")
    body = {
        "client_name": "Finance Dashboard", "language": "en", "country_codes": ["US"],
        "user": {"client_user_id": "me"}, "hosted_link": {},
    }
    if again:
        body["access_token"] = again.access_token
        if kind == "investments" and not again.holdings:  # not allowed yet
            body["additional_consented_products"] = [_PRODUCT[kind]]
    else:
        body["products"] = [_PRODUCT[kind]]
        if kind == "bank":
            body["transactions"] = {"days_requested": HISTORY_DAYS}
    answer = plaid.post("/link/token/create", body)
    pending = PendingLink(
        id=uuid4().hex, link_token=answer["link_token"], kind=kind, environment=plaid.environment,
        created=datetime.now(UTC), connection_id=again.id if again else None,
    )
    live.pending.append(pending)
    return pending, answer["hosted_link_url"]


def finish(live: LiveFile, plaid: PlaidClient, pending: PendingLink) -> tuple[State, list[Connection]]:
    """The state, and the connections to sync now. The caller must save live right away: it holds the new tokens."""
    try:
        sessions = plaid.post("/link/token/get", {"link_token": pending.link_token}).get("link_sessions") or []
    except PlaidError:
        if datetime.now(UTC) - pending.created < _KEPT:
            raise
        sessions = []
    results = [r for s in sessions for r in (s.get("results") or {}).get("item_add_results") or []]
    if results and not pending.connection_id:
        connected = [_connect(live, plaid, pending.kind, r) for r in results]
        live.pending.remove(pending)  # last, so a failed exchange is tried again
        return "done", connected
    finished = [s for s in sessions if s.get("finished_at")]
    # Signing in again can list a result too, for the same login; the token we have still works.
    if results or finished:
        live.pending.remove(pending)
        if pending.connection_id and (results or not finished[-1].get("exit")):
            again = [c for c in live.connections if c.id == pending.connection_id]
            for c in again:
                if c.kind != pending.kind:
                    c.kind, c.cursor, c.history_ready = pending.kind, None, False
                    c.transactions = []
            return "done", again
        return "cancelled", []
    if datetime.now(UTC) - pending.created > _GIVEN_UP:
        live.pending.remove(pending)
        return "cancelled", []
    return "waiting", []


def _connect(live: LiveFile, plaid: PlaidClient, kind: Kind, result: dict) -> Connection:
    answer = plaid.post("/item/public_token/exchange", {"public_token": result["public_token"]})
    connection = Connection(
        id=answer["item_id"], access_token=answer["access_token"], kind=kind, environment=plaid.environment,
        institution=(result.get("institution") or {}).get("name") or "Bank",
    )
    # The same login connected twice: keep one, with the choices made for its accounts.
    for old in [c for c in live.connections if c.id == connection.id]:
        connection.accounts = connection.accounts or old.accounts
        live.connections.remove(old)
    live.connections.append(connection)
    if plaid.environment == "production":
        live.logins_used += 1
    return connection
