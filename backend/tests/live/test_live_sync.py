import pytest

from app.categorize import taxonomy
from app.categorize.builtin import _PLAID_HINTS, bank_hint
from app.live import convert, file
from app.live.file import Connection, LiveFile
from app.live.plaid import PlaidError, load_keys
from app.live.sync import sync
from app.models import AccountType, HoldingKind
from tests.live.fake_plaid import TODAY, FakePlaid, raw_account, raw_transaction


def connection(kind="bank", **extra) -> Connection:
    return Connection(id="item-1", institution="Sample Bank", kind=kind, environment="production", access_token="x", **extra)


def test_bank_sync_reads_accounts_balances_and_transactions():
    c = connection()
    sync(c, FakePlaid().client(), TODAY)
    assert c.error is None and c.last_sync
    assert (c.accounts[0].type, c.accounts[0].mask) == (AccountType.CREDIT_CARD, "1111")
    assert (c.balances[0].balance, c.balances[0].credit_limit, c.balances[0].date) == (250.0, 5000.0, TODAY)
    assert [(t.id, t.amount) for t in c.transactions] == [("plaid-t1", -40.0), ("plaid-t2", -60.0)]


def test_next_sync_applies_changes_and_removals_and_keeps_choices():
    plaid, c = FakePlaid(), connection()
    sync(c, plaid.client(), TODAY)
    c.accounts[0].use_as = "new"
    plaid.pages.append({"modified": [raw_transaction(2, "2030-03-05", 65.0)], "removed": [{"transaction_id": "t1"}]})
    sync(c, plaid.client(), TODAY)
    assert [(t.id, t.amount) for t in c.transactions] == [("plaid-t2", -65.0)]
    assert c.accounts[0].use_as == "new"
    assert len(c.balances) == 1  # one a day


def test_history_is_ready_once_a_sync_brings_nothing_new():
    plaid, c = FakePlaid(), connection()
    ready = []
    for more in (None, {"added": [raw_transaction(3, "2029-01-05", 5.0)]}, None, {"added": [raw_transaction(4, "2030-03-09", 5.0)]}):
        if more:
            plaid.pages.append(more)
        sync(c, plaid.client(), TODAY)
        ready.append(c.history_ready)
    assert ready == [False, False, True, True]


def test_pending_transactions_wait_until_they_post():
    plaid, c = FakePlaid(), connection()
    plaid.pages = [{"added": [raw_transaction(1, "2030-03-05", 5.0, pending=True)]}]
    sync(c, plaid.client(), TODAY)
    assert c.transactions == []


def test_starts_over_when_transactions_change_between_pages():
    plaid, c = FakePlaid(), connection()
    plaid.errors["/transactions/sync"] = ["TRANSACTIONS_SYNC_MUTATION_DURING_PAGINATION"]
    sync(c, plaid.client(), TODAY)
    assert c.error is None and len(c.transactions) == 2


def test_a_problem_is_noted_and_old_data_kept():
    plaid, c = FakePlaid(), connection()
    sync(c, plaid.client(), TODAY)
    plaid.errors["/accounts/get"] = ["ITEM_LOGIN_REQUIRED"]
    sync(c, plaid.client(), TODAY)
    assert c.needs_login and c.error and len(c.transactions) == 2


def test_investments_sync_reads_holdings_and_only_money_moved():
    c = connection("investments")
    sync(c, FakePlaid().client(), TODAY)
    assert c.accounts[0].type is AccountType.RETIREMENT
    assert [(h.symbol, h.kind, h.value, h.cost) for h in c.holdings] == [
        ("SMPL", HoldingKind.ETF, 1000.0, 800.0), ("Sample Cash", HoldingKind.CASH, 100.0, None)]
    assert [(t.description, t.amount) for t in c.transactions] == [("Sample Bank contribution", 200.0)]
    assert [p.amount for p in c.contributions] == [50.0]
    sync(c, FakePlaid().client(), TODAY)
    assert (len(c.transactions), len(c.contributions)) == (1, 1)


@pytest.mark.parametrize("kind, subtype, want", [
    ("depository", "checking", AccountType.CHECKING), ("depository", "money market", AccountType.SAVINGS),
    ("investment", "brokerage", AccountType.BROKERAGE), ("investment", "401k", AccountType.RETIREMENT),
    ("investment", "crypto exchange", AccountType.CRYPTO), ("loan", "auto", AccountType.LOAN),
])
def test_account_types(kind, subtype, want):
    assert convert.account_type(kind, subtype) is want


def test_a_bank_connection_leaves_investment_accounts_to_the_other_kind():
    plaid, c = FakePlaid(), connection()
    plaid.accounts.append(raw_account("acc-ira", "investment", "roth", "2222", 1100.0))
    sync(c, plaid.client(), TODAY)
    assert [a.id for a in c.accounts] == ["acc-card"] and len(c.balances) == 1


@pytest.mark.parametrize("security, want", [
    ({"type": "cash", "ticker_symbol": "BTC", "is_cash_equivalent": True}, HoldingKind.CRYPTO),
    ({"type": "mutual fund", "ticker_symbol": "SMPXX", "is_cash_equivalent": True}, HoldingKind.CASH),
    ({"type": None, "ticker_symbol": None}, HoldingKind.OTHER),
])
def test_holding_kinds(security, want):
    raw = {"account_id": "a", "quantity": 1, "institution_price": 5.0, "institution_value": 5.0, "cost_basis": None}
    assert convert.holding(raw, security, TODAY).kind is want


def test_plaid_hints_are_real_categories_and_the_closest_wins():
    assert set(_PLAID_HINTS.values()) <= set(taxonomy.CATEGORIES)
    assert bank_hint("FOOD_AND_DRINK_GROCERIES").endswith("Groceries")
    assert bank_hint("FOOD_AND_DRINK_COFFEE").endswith("Eating out")
    assert bank_hint("INCOME_WAGES") is None and bank_hint(None) is None


def test_keys_are_none_until_filled_in(tmp_path):
    assert load_keys(tmp_path) is None
    (tmp_path / "plaid.json").write_text('{"client_id": "", "secret": "", "environment": "sandbox"}')
    assert load_keys(tmp_path) is None
    (tmp_path / "plaid.json").write_text('{"client_id": "a", "secret": "hidden-one"}')
    keys = load_keys(tmp_path)
    assert keys.environment == "sandbox" and "hidden-one" not in repr(keys)


def test_errors_never_hold_the_secret():
    plaid = FakePlaid()
    plaid.errors["/accounts/get"] = ["SAMPLE_ERROR"]
    with pytest.raises(PlaidError) as caught:
        plaid.client().post("/accounts/get", {"access_token": "access-secret-1"})
    assert "secret" not in str(caught.value)


def test_file_round_trip(tmp_path):
    file.save(LiveFile(connections=[connection()], logins_used=3), tmp_path)
    assert file.load(tmp_path).connections[0].access_token == "x"
    assert [p.name for p in tmp_path.iterdir()] == ["live.json"]
