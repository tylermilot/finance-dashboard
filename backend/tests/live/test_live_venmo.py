from datetime import date

import pytest

from app.live.file import Connection, LiveAccount, LiveFile
from app.live.merge import merge
from app.live.venmo import as_on_statement
from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction

CHECKING = AccountType.CHECKING


def txn(id, account, day, amount, description):
    return Transaction(id=id, account_id=account, date=date.fromisoformat(day), description=description, amount=amount)


@pytest.mark.parametrize("description, want", [
    ('Sam Example "Dinner"', "Venmo Sam Example: Dinner"),
    ('Sam Example "The "big" one"', 'Venmo Sam Example: The "big" one'),
    ('Sam Example ""', "Venmo Sam Example"),
    ("Standard transfer", "Venmo transfer to bank"), ("Instant transfer", "Venmo transfer to bank"),
    ("Add money From SAMPLE BANK (0000)", "Venmo transfer from bank"),
    ("Instant Add money From Visa Debit (0000)", "Venmo transfer from bank"),
    ("Venmo Sam Example: Dinner", "Venmo Sam Example: Dinner"), ("Something else", "Something else"),
])
def test_live_activity_is_worded_like_the_statements(description, want):
    assert as_on_statement(txn("t", "a", "2030-03-01", -5.0, description)).description == want


def merged(payments, bank=(), live_bank=()):
    data = FinanceData(
        accounts=[Account(id="venmo", name="Venmo", institution="Venmo", type=CHECKING),
                  Account(id="sample-checking-1", name="Checking", institution="Sample", type=CHECKING)],
        balances=[BalanceSnapshot(account_id="venmo", date=date(2030, 2, 28), balance=50.0)],
        transactions=[txn(f"b{n}", "sample-checking-1", *b) for n, b in enumerate(bank)],
    )
    live = LiveFile(connections=[
        Connection(id="v", institution="Venmo - Personal", environment="production", access_token="x",
                   accounts=[LiveAccount(id="acc", name="Venmo", institution="Venmo", type=CHECKING, use_as="venmo")],
                   transactions=[txn(f"v{n}", "acc", *p) for n, p in enumerate(payments)]),
        Connection(id="s", institution="Sample Bank", environment="production", access_token="x",
                   accounts=[LiveAccount(id="chk", name="Checking", institution="Sample", type=CHECKING, use_as="sample-checking-1")],
                   transactions=[txn(f"l{n}", "chk", *b) for n, b in enumerate(live_bank)]),
    ])
    return [t.id for t in merge(data, live).transactions]


CHARGE = ("2030-03-04", -30.0, "POS DEBIT VENMO *SAM EXAMP")


@pytest.mark.parametrize("where", ["bank", "live_bank"])
def test_a_payment_charged_to_your_bank_counts_only_there(where):
    ids = merged([("2030-03-02", -30.0, 'Sam Example "Golf"'), ("2030-03-03", -30.0, 'Sam Example "Tacos"')], **{where: [CHARGE]})
    assert ids == ["v1", "b0" if where == "bank" else "l0"]  # one charge, so only one payment is dropped


@pytest.mark.parametrize("bank", [
    ("2030-03-04", -30.0, "SAMPLE SHOP"), ("2030-03-20", -30.0, CHARGE[2]), ("2030-03-04", -31.0, CHARGE[2]), ("2030-03-04", 30.0, CHARGE[2]),
])
def test_other_charges_do_not_hide_a_payment(bank):
    assert "v0" in merged([("2030-03-02", -30.0, 'Sam Example "Golf"')], bank=[bank])
