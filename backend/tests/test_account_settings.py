from datetime import date

from app import account_settings
from app.account_settings import AccountSettings
from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction


def card(account_id: str) -> Account:
    return Account(id=account_id, name=account_id, institution="Bank", type=AccountType.CREDIT_CARD)


DATA = FinanceData(
    accounts=[card("old"), card("new")],
    balances=[
        BalanceSnapshot(account_id="old", date=date(2030, 1, 1), balance=100.0),
        BalanceSnapshot(account_id="new", date=date(2030, 2, 1), balance=0.0),
    ],
    transactions=[
        Transaction(id="t1", account_id="old", date=date(2030, 1, 1), description="x", amount=-100.0),
    ],
)


def test_merge_moves_history_to_new_account():
    merged = account_settings.apply(DATA, AccountSettings(merge={"old": "new"}))
    assert [a.id for a in merged.accounts] == ["new"]
    assert {b.account_id for b in merged.balances} == {"new"}
    assert merged.transactions[0].account_id == "new"
    assert merged.transactions[0].id == "t1"  # ids stay stable


def test_merge_into_unknown_account_is_ignored():
    merged = account_settings.apply(DATA, AccountSettings(merge={"old": "missing"}))
    assert [a.id for a in merged.accounts] == ["old", "new"]


def test_load_reads_local_file(isolated_data_dir):
    isolated_data_dir.mkdir(parents=True)
    (isolated_data_dir / "accounts.json").write_text('{"merge": {"a": "b"}}')
    assert account_settings.load(isolated_data_dir).merge == {"a": "b"}


def test_load_without_file_is_empty(isolated_data_dir):
    assert account_settings.load(isolated_data_dir) == AccountSettings()


def test_names_rename_accounts_after_merging():
    settings = AccountSettings(merge={"old": "new"}, names={"new": "Travel Card"})
    merged = account_settings.apply(DATA, settings)
    assert [(a.id, a.name) for a in merged.accounts] == [("new", "Travel Card")]
