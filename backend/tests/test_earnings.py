from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.models import ContributionBy, FinanceData, Paycheck, PayItem, PayItemKind, RetirementContribution
from app.services.earnings import compute_earnings
from app.sources.real import RealDataSource


def paycheck(day: date, regular: float, bonus: float, net: float, estimated: bool = False) -> Paycheck:
    items = [PayItem(kind=PayItemKind.EARNING, label="Regular", amount=regular, category="Income")]
    if bonus:
        items.append(PayItem(kind=PayItemKind.EARNING, label="Bonus", amount=bonus, category="Bonus"))
    return Paycheck(id=day.isoformat(), pay_date=day, period_start=day, period_end=day,
                    gross=regular + bonus, net=net, items=items, estimated=estimated)


def contribution(n: int, by: ContributionBy, amount: float) -> RetirementContribution:
    return RetirementContribution(id=str(n), account_id="plan", date=date(2032, 2, 14), by=by, source="X", amount=amount)


SOURCE = RealDataSource(FinanceData(
    paychecks=[
        paycheck(date(2030, 6, 15), 1000.0, 0, 700.0, estimated=True),
        paycheck(date(2032, 3, 15), 1200.0, 0, 800.0),
        paycheck(date(2032, 3, 31), 0.0, 500.0, 300.0),
    ],
    retirement_contributions=[contribution(1, ContributionBy.EMPLOYER, 90.0), contribution(2, ContributionBy.YOU, 60.0)],
))


def test_by_year_splits_pay_bonus_and_match_and_keeps_empty_years():
    e = compute_earnings(SOURCE)
    assert e.years == [2030, 2031, 2032]
    first, empty, last = e.periods
    assert (first.gross, first.estimated, first.take_home) == (1000.0, 1000.0, 700.0)
    assert empty.gross == 0
    assert (last.regular, last.bonus, last.gross, last.take_home) == (1200.0, 500.0, 1700.0, 1100.0)
    assert last.employer_match == 90.0  # your own contributions already are part of gross pay
    assert e.total.gross == 2700.0 and e.total.employer_match == 90.0


def test_by_month_has_twelve_months_of_the_chosen_year_only():
    e = compute_earnings(SOURCE, 2032)
    assert [p.month for p in e.periods] == list(range(1, 13))
    assert e.periods[1].employer_match == 90.0 and e.periods[2].gross == 1700.0
    assert e.total.gross == 1700.0


def test_no_paychecks_and_mock_endpoint():
    empty = compute_earnings(RealDataSource(FinanceData()))
    assert empty.years == [] and empty.periods == [] and empty.total is None
    body = TestClient(app).get("/api/earnings", params={"source": "mock"}).json()
    assert body["years"] == [2025, 2026]
    assert all(p["gross"] > p["take_home"] > 0 and p["employer_match"] > 0 for p in body["periods"])
