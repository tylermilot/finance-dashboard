import json
from datetime import date

import pytest
from pydantic import ValidationError

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.services.subscriptions import compute_subscriptions
from app.sources.mock import MockDataSource
from app.sources.real import RealDataSource
from app.subscriptions import Subscription, load

TODAY = date(2030, 12, 31)


def charge(day: str, description: str, amount: float, account: str = "card", category: str | None = None) -> Transaction:
    return Transaction(id=f"{day}-{description}-{amount}", account_id=account, date=date.fromisoformat(day),
                       description=description, amount=-amount, category=category)


def compute(transactions: list[Transaction], *subs: Subscription, known_until: str = "2030-12-20"):
    data = FinanceData(
        accounts=[Account(id="card", name="Card", institution="X", type=AccountType.CREDIT_CARD)],
        balances=[BalanceSnapshot(account_id="card", date=date.fromisoformat(known_until), balance=0.0)],
        transactions=transactions,
    )
    return compute_subscriptions(RealDataSource(data, subscriptions=list(subs)), today=TODAY)


def test_current_monthly_and_yearly():
    got = compute(
        [charge("2030-11-10", "TV", 10.0), charge("2030-12-10", "TV", 12.0), charge("2030-03-01", "PHONE", 240.0)],
        Subscription(name="TV", match="^tv"), Subscription(name="Phone", match="phone", every="year"),
    )
    assert [(s.name, s.price, s.per_month, s.paid) for s in got.current] == [("Phone", 240.0, 20.0, 240.0), ("TV", 12.0, 12.0, 22.0)]
    assert [s.next_due for s in got.current] == [date(2031, 3, 1), date(2031, 1, 10)]
    assert (got.per_month, got.per_year) == (32.0, 384.0)


def test_ended_when_the_next_charge_never_came():
    got = compute([charge("2030-08-31", "TV", 10.0)], Subscription(name="TV", match="TV"))
    assert got.current == [] and got.per_month == 0
    assert (got.previous[0].name, got.previous[0].next_due) == ("TV", None)


def test_stays_current_when_statements_stop_before_the_due_date():
    got = compute([charge("2030-08-31", "TV", 10.0)], Subscription(name="TV", match="TV"), known_until="2030-09-05")
    assert (got.current[0].next_due, got.current[0].awaiting_statement) == (date(2030, 9, 30), True)


def test_ended_by_hand():
    got = compute([charge("2030-12-10", "TV", 10.0)], Subscription(name="TV", match="TV", ended=True))
    assert [s.name for s in got.previous] == ["TV"]


def test_a_long_gap_makes_a_second_period():
    days = ["2029-01-05", "2029-02-05", "2030-11-05", "2030-12-05"]
    got = compute([charge(d, "GYM", 20.0) for d in days], Subscription(name="Gym", match="GYM"))
    assert [(p.first.isoformat(), p.last.isoformat()) for p in got.current[0].periods] == [(days[0], days[1]), (days[2], days[3])]


def test_small_charges_and_same_day_fees_do_not_set_the_price():
    got = compute(
        [charge("2030-12-05", "CINEMA", 25.0), charge("2030-12-05", "CINEMA", 60.0), charge("2030-12-09", "CINEMA", 2.0)],
        Subscription(name="Cinema", match="CINEMA", min=20),
    )
    assert (got.current[0].price, got.current[0].charges) == (25.0, 2)


def test_shared_with_a_payment_no_statement_shows():
    club = Subscription(name="Club", match="CLUB", every="year", share=20,
                        payments=[{"date": "2030-05-01", "amount": 20}])
    got = compute([charge("2028-04-10", "CLUB", 15.0), charge("2029-04-10", "CLUB", 40.0)], club).current[0]
    assert (got.price, got.shared, got.paid, got.charges) == (20.0, True, 55.0, 3)
    assert (got.next_due, got.awaiting_statement) == (date(2031, 5, 1), False)


def test_possible_and_not_found():
    days = ["2030-10-10", "2030-11-10", "2030-12-10"]
    got = compute(
        [charge(d, "MUSIC", 9.0) for d in days]
        + [charge(d, "LANDLORD", 900.0, category="Take Home > Home > Rent") for d in days]
        + [charge(d, "CAFE", 5.0) for d in ("2030-12-01", "2030-12-10", "2030-12-12")],
        Subscription(name="TV", match="TV"),
    )
    assert [(p.description, p.price) for p in got.possible] == [("MUSIC", 9.0)]
    assert got.not_found == ["TV"]


def test_load_reads_the_local_file(isolated_data_dir):
    assert load(isolated_data_dir) == []
    isolated_data_dir.mkdir(parents=True)
    path = isolated_data_dir / "subscriptions.json"
    path.write_text(json.dumps({"subscriptions": [{"name": "Phone", "match": "PHONE", "every": "year"}]}))
    assert load(isolated_data_dir)[0].every == "year"
    path.write_text(json.dumps({"subscriptions": [{"name": "Phone", "match": "PHONE", "evry": "year"}]}))
    with pytest.raises(ValidationError):
        load(isolated_data_dir)


def test_mock_has_current_and_previous():
    got = compute_subscriptions(MockDataSource(), today=date(2026, 12, 1))
    assert {s.every for s in got.current} == {"month", "year"}
    assert len(got.previous) == 1 and got.not_found == []
