from datetime import date

import pytest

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


def test_manual_accounts_add_hand_entered_balances():
    manual = {
        "id": "manual-401k", "name": "401(k)", "institution": "Sample", "type": "retirement",
        "balances": [{"date": "2030-01-31", "balance": 1000.0}],
    }
    merged = account_settings.apply(DATA, AccountSettings.model_validate({"manual": [manual]}))
    assert [a.id for a in merged.accounts] == ["old", "new", "manual-401k"]
    assert merged.accounts[-1].type is AccountType.RETIREMENT
    assert [(b.date, b.balance) for b in merged.balances if b.account_id == "manual-401k"] == [(date(2030, 1, 31), 1000.0)]


def test_manual_balance_does_not_override_a_parsed_statement():
    manual = {"id": "new", "name": "new", "institution": "Bank", "type": "credit_card",
              "balances": [{"date": "2030-02-01", "balance": 999.0}, {"date": "2030-03-01", "balance": 5.0}]}
    merged = account_settings.apply(DATA, AccountSettings.model_validate({"manual": [manual]}))
    assert [a.id for a in merged.accounts] == ["old", "new"]
    assert [(b.date.month, b.balance) for b in merged.balances if b.account_id == "new"] == [(2, 0.0), (3, 5.0)]


def test_manual_holdings_must_add_up_to_that_days_balance():
    holding = {"date": "2030-01-31", "symbol": "SMPLX", "name": "Sample Fund", "kind": "fund", "quantity": 10, "price": 100, "value": 1000}
    manual = {"id": "manual-401k", "name": "401(k)", "institution": "Sample", "type": "retirement",
              "balances": [{"date": "2030-01-31", "balance": 1000.0}], "holdings": [holding]}
    settings = AccountSettings.model_validate({"manual": [manual]})
    merged = account_settings.apply(DATA, settings)
    assert [(h.account_id, h.symbol, h.value, h.cost) for h in merged.holdings] == [("manual-401k", "SMPLX", 1000.0, None)]
    assert account_settings.apply(merged, settings).holdings == merged.holdings  # applied twice, added once

    with pytest.raises(ValueError, match="add up to 900.00"):
        AccountSettings.model_validate({"manual": [manual | {"holdings": [holding | {"value": 900}]}]})
