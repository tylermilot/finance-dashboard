from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.models import FinanceData, Transaction
from app.services.spending import compute_spending
from app.sources.real import RealDataSource


def txn(n: int, day: date, amount: float, category: str | None) -> Transaction:
    return Transaction(id=str(n), account_id="a", date=day, description="x", amount=amount, category=category)


SOURCE = RealDataSource(FinanceData(transactions=[
    txn(1, date(2030, 1, 5), -100.0, "Take Home > Food > Groceries"),
    txn(2, date(2030, 1, 9), -40.0, "Take Home > Food > Eating out"),
    txn(3, date(2030, 2, 1), -1000.0, "Take Home > Home > Rent"),
    txn(4, date(2030, 2, 3), 10.0, "Take Home > Food > Groceries"),     # refund
    txn(5, date(2030, 2, 4), -30.0, "Take Home > Savings"),
    txn(6, date(2030, 2, 4), -500.0, "Transfer"),                       # not spending
    txn(7, date(2030, 2, 6), 2000.0, "Income"),
    txn(70, date(2030, 2, 7), 9.0, "Income > Interest"),
    txn(8, date(2030, 2, 7), -25.0, None),
    txn(9, date(2031, 3, 1), 50.0, "Take Home > Savings"),                 # only a refund that month
]))


def test_all_time_totals_by_category_and_subcategory():
    s = compute_spending(SOURCE)
    assert [(c.name, c.amount) for c in s.categories] == [("Home", 1000.0), ("Food", 130.0)]
    food = s.categories[1]
    assert [(a.name, a.amount) for a in food.subcategories] == [("Groceries", 90.0), ("Eating out", 40.0)]
    assert s.total == 1130.0 and s.uncategorized == 25.0
    assert s.years == [2030, 2031] and s.months == {2030: [1, 2], 2031: [3]}


def test_month_filter_and_refund_only_category_is_dropped():
    feb = compute_spending(SOURCE, 2030, 2)
    assert [(c.name, c.amount, [a.name for a in c.subcategories]) for c in feb.categories] == [
        ("Home", 1000.0, ["Rent"]), ("Savings", 30.0, []),
    ]
    assert compute_spending(SOURCE, 2031, 3).categories == []


def test_color_order_is_all_time_so_it_does_not_change_with_the_period():
    assert compute_spending(SOURCE, 2030, 1).color_order == compute_spending(SOURCE).color_order


def test_endpoint_serves_mock_data_and_rejects_month_without_year():
    client = TestClient(app)
    body = client.get("/api/spending", params={"source": "mock", "year": 2026}).json()
    assert body["period"] == {"year": 2026, "month": None}
    assert body["total"] > 0 and len(body["categories"]) >= 8
    assert client.get("/api/spending", params={"source": "mock", "month": 3}).status_code == 422


def test_always_own_color_category_gets_a_slot_even_when_small():
    from app.services.spending import COLOR_SLOTS, _color_order
    ranked = [f"Big {i}" for i in range(COLOR_SLOTS + 3)] + ["Health"]
    order = _color_order(ranked)
    assert len(order) == COLOR_SLOTS and order[-1] == "Health" and f"Big {COLOR_SLOTS - 1}" not in order
    assert _color_order(["A", "B"]) == ["A", "B"]  # no Health spending: nothing reserved


def test_only_income_besides_pay_is_other_income():
    from app.services.spending import _other_income
    pay, interest = txn(1, date(2030, 2, 6), 2000.0, "Income"), txn(2, date(2030, 2, 7), 9.0, "Income > Interest")
    assert _other_income([pay, interest]) == {"Interest": 9.0}
