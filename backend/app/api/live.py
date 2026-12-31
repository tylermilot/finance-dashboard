"""Live accounts: what is connected, connecting more, and refreshing.

The only part of the API that changes anything, so those calls need the X-Dashboard header. A browser
won't let another website send it here without permission, which main.py never gives.
"""

from datetime import UTC, date, datetime, timedelta
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app import store
from app.config import load_settings
from app.live import file, link, merge
from app.live.file import NEW, SKIP, Connection, Kind, LiveFile
from app.live.plaid import Environment, PlaidClient, PlaidError, load_keys
from app.live.sync import sync
from app.models import AccountType

LOGINS_ALLOWED = 10  # on Plaid's Trial plan
_STALE = timedelta(hours=6)

# One change at a time: two at once could overwrite each other's tokens.
_lock = Lock()


class LiveAccountView(BaseModel):
    id: str
    name: str
    mask: str | None
    type: AccountType
    balance: float | None
    use_as: str | None
    # Ids of the statement accounts it could continue.
    could_be: list[str]
    # The last day the statements cover; live data starts after it.
    statements_until: date | None


class ConnectionView(BaseModel):
    """A connection without its access token, which never leaves the backend."""

    id: str
    institution: str
    kind: Kind
    last_sync: datetime | None
    history_ready: bool
    error: str | None
    needs_login: bool
    lists_investments: bool
    accounts: list[LiveAccountView]


class StatementAccount(BaseModel):
    id: str
    name: str
    institution: str


class LiveStatus(BaseModel):
    # None until the keys are in data/plaid.json.
    environment: Environment | None
    logins_used: int = 0
    logins_allowed: int = LOGINS_ALLOWED
    # True when a refresh is due.
    stale: bool = False
    pending: list[str] = []
    connections: list[ConnectionView] = []
    statement_accounts: list[StatementAccount] = []


class StartLink(BaseModel):
    # "bank" when left out, or what the connection already is.
    kind: Kind | None = None
    # To sign in again to a bank that is already connected; with another kind, to allow that too.
    connection_id: str | None = None


class LinkStarted(BaseModel):
    id: str
    url: str


class LinkState(BaseModel):
    state: link.State


class Choice(BaseModel):
    use_as: str


def _from_dashboard(x_dashboard: Annotated[str | None, Header()] = None) -> None:
    if x_dashboard is None:
        raise HTTPException(403, "missing X-Dashboard header")


def plaid_client() -> PlaidClient:
    keys = load_keys(load_settings().data_dir)
    if keys is None:
        raise HTTPException(409, "no Plaid keys in data/plaid.json")
    return PlaidClient(keys)


router = APIRouter(prefix="/api/live", tags=["live"])
changes = APIRouter(dependencies=[Depends(_from_dashboard)])
Plaid = Annotated[PlaidClient, Depends(plaid_client)]


def _failed(exc: PlaidError) -> HTTPException:
    return HTTPException(502, str(exc))


def _find(live: LiveFile, connection_id: str, environment: Environment) -> Connection:
    try:
        found = live.connection(connection_id)
    except KeyError:
        found = None
    if found is None or found.environment != environment:
        raise HTTPException(404, "no such connection")
    return found


def _refresh(live: LiveFile, connections: list[Connection], plaid: PlaidClient) -> None:
    """Sync, match and categorize, then save."""
    data_dir = load_settings().data_dir
    data = store.load(data_dir)
    for c in connections:
        sync(c, plaid, date.today())
        merge.match_accounts(c, data, live)
        file.save(live, data_dir)
    merge.set_categories(data, live, data_dir)
    file.save(live, data_dir)


@router.get("", response_model=LiveStatus)
def get_status() -> LiveStatus:
    data_dir = load_settings().data_dir
    keys = load_keys(data_dir)
    if keys is None:
        return LiveStatus(environment=None)
    live, data = file.load(data_dir), store.load(data_dir)
    until = merge.covered_until(data)
    mine = [c for c in live.connections if c.environment == keys.environment]
    views = []
    for c in mine:
        latest = {b.account_id: b.balance for b in sorted(c.balances, key=lambda b: b.date)}
        views.append(ConnectionView(**c.model_dump(exclude={"accounts"}), accounts=[
            LiveAccountView(
                **a.model_dump(), balance=latest.get(a.id), statements_until=until.get(a.use_as or ""),
                could_be=[s.id for s in data.accounts if merge.fits(a, s)],
            ) for a in c.accounts
        ]))
    due = datetime.now(UTC) - _STALE
    return LiveStatus(
        environment=keys.environment, logins_used=live.logins_used,
        stale=any(not c.needs_login and (c.last_sync is None or c.last_sync < due) for c in mine),
        pending=[p.id for p in live.pending if p.environment == keys.environment], connections=views,
        statement_accounts=[StatementAccount(**a.model_dump()) for a in data.accounts],
    )


@changes.post("/link", response_model=LinkStarted)
def start_link(body: StartLink, plaid: Plaid) -> LinkStarted:
    data_dir = load_settings().data_dir
    with _lock:
        live = file.load(data_dir)
        again = _find(live, body.connection_id, plaid.environment) if body.connection_id else None
        if again is None and plaid.environment == "production" and live.logins_used >= LOGINS_ALLOWED:
            raise HTTPException(409, f"all {LOGINS_ALLOWED} logins of the Trial plan are used")
        try:
            pending, url = link.start(live, plaid, body.kind, again)
        except PlaidError as exc:
            raise _failed(exc) from exc
        file.save(live, data_dir)
    return LinkStarted(id=pending.id, url=url)


@changes.post("/link/{link_id}/finish", response_model=LinkState)
def finish_link(link_id: str, plaid: Plaid) -> LinkState:
    data_dir = load_settings().data_dir
    with _lock:
        live = file.load(data_dir)
        pending = next((p for p in live.pending if p.id == link_id and p.environment == plaid.environment), None)
        if pending is None:  # another tab got here first
            return LinkState(state="done")
        try:
            state, connections = link.finish(live, plaid, pending)
        except PlaidError as exc:
            raise _failed(exc) from exc
        finally:
            file.save(live, data_dir)  # the new token is in here: before anything else can fail
        if connections:
            _refresh(live, connections, plaid)
    return LinkState(state=state)


@changes.post("/sync", response_model=LiveStatus)
def sync_all(plaid: Plaid) -> LiveStatus:
    with _lock:
        live = file.load(load_settings().data_dir)
        _refresh(live, [c for c in live.connections if c.environment == plaid.environment], plaid)
    return get_status()


@changes.post("/connections/{connection_id}/accounts/{account_id}", response_model=LiveStatus)
def choose_account(connection_id: str, account_id: str, body: Choice, plaid: Plaid) -> LiveStatus:
    data_dir = load_settings().data_dir
    with _lock:
        live, data = file.load(data_dir), store.load(data_dir)
        connection = _find(live, connection_id, plaid.environment)
        account = next((a for a in connection.accounts if a.id == account_id), None)
        if account is None:
            raise HTTPException(404, "no such account")
        if body.use_as not in (NEW, SKIP):
            if not any(s.id == body.use_as and merge.fits(account, s) for s in data.accounts):
                raise HTTPException(422, "that is not an account it can continue")
            others = [a for c in live.connections if c.environment == plaid.environment for a in c.accounts if a is not account]
            if any(a.use_as == body.use_as for a in others):
                raise HTTPException(409, "another live account already continues that one")
        account.use_as = body.use_as
        merge.set_categories(data, live, data_dir)
        file.save(live, data_dir)
    return get_status()


@changes.delete("/connections/{connection_id}", response_model=LiveStatus)
def disconnect(connection_id: str, plaid: Plaid) -> LiveStatus:
    """Ends Plaid's access and deletes what was fetched. The Trial plan does not give the login back."""
    data_dir = load_settings().data_dir
    with _lock:
        live = file.load(data_dir)
        connection = _find(live, connection_id, plaid.environment)
        try:
            plaid.post("/item/remove", {"access_token": connection.access_token})
        except PlaidError as exc:
            if exc.code != "ITEM_NOT_FOUND":  # already gone at Plaid
                raise _failed(exc) from exc
        live.connections.remove(connection)
        file.save(live, data_dir)
    return get_status()


router.include_router(changes)
