from datetime import date

from app.income_estimates import IncomeSettings, Salary, apply
from app.models import ContributionBy, FinanceData, Paycheck, PayItem, PayItemKind, RetirementContribution, Transaction


def stub(day: date) -> Paycheck:
    items = [
        PayItem(kind=PayItemKind.EARNING, label="Regular", amount=1000.0, category="Income"),
        PayItem(kind=PayItemKind.TAX, label="Fed", amount=200.0, category="Taxes > Federal"),
        PayItem(kind=PayItemKind.PRE_TAX, label="401K", amount=50.0, category="Retirement"),
        PayItem(kind=PayItemKind.TAXABLE_BENEFIT, label="Life", amount=3.0),
    ]
    return Paycheck(id=day.isoformat(), pay_date=day, period_start=day, period_end=day, gross=1000.0, net=750.0, items=items)


def deposit(n: int, day: date, amount: float) -> Transaction:
    return Transaction(id=f"d{n}", account_id="bank", date=day, description="DEPOSIT PAID FROM SAMPLE EMP LOYER", amount=amount)


DATA = FinanceData(
    paychecks=[stub(date(2030, 3, 15)), stub(date(2030, 3, 31))],
    transactions=[deposit(1, date(2030, 2, 14), 900.0), deposit(2, date(2030, 2, 27), 100.0)],
)


def test_salary_fills_half_months_without_paystubs_using_real_shares():
    settings = IncomeSettings(salaries=[Salary(start=date(2030, 1, 1), end=date(2030, 3, 31), annual_gross=24_000)])
    out = apply(DATA, settings, today=date(2031, 1, 1))
    est = [p for p in out.paychecks if p.estimated]
    assert [p.pay_date for p in est] == [date(2030, 1, 15), date(2030, 1, 31), date(2030, 2, 15), date(2030, 2, 28)]
    jan = est[0]
    assert jan.gross == 1000.0 and jan.net == 750.0  # 25% deducted, like the real stubs
    assert {i.category: i.amount for i in jan.items} == {"Income": 1000.0, "Taxes > Federal": 200.0, "Retirement": 50.0}


def test_deposits_set_take_home_pay_unless_split_across_accounts():
    settings = IncomeSettings(salaries=[Salary(start=date(2030, 2, 1), end=date(2030, 2, 28), annual_gross=24_000,
                                               deposits="PaidFromSampleEmployer")])
    feb15, feb28 = [p for p in apply(DATA, settings, today=date(2031, 1, 1)).paychecks if p.estimated]
    # 900 is the whole paycheck: gross grows to match (900 / 0.75), deductions fill the rest.
    assert feb15.net == 900.0 and feb15.gross == 1200.0
    assert round(sum(i.amount for i in feb15.items[1:]), 2) == 300.0
    # 100 is far below the 750 expected: only part of the pay landed here, so estimate instead.
    assert feb28.net == 750.0


def test_rerunning_replaces_earlier_estimates_and_stops_at_today():
    settings = IncomeSettings(salaries=[Salary(start=date(2030, 1, 1), end=date(2030, 12, 31), annual_gross=24_000)])
    once = apply(DATA, settings, today=date(2030, 2, 20))
    twice = apply(once, settings, today=date(2030, 2, 20))
    assert [p.id for p in once.paychecks] == [p.id for p in twice.paychecks]
    assert max(p.pay_date for p in twice.paychecks if p.estimated) == date(2030, 2, 15)


def test_actual_retirement_contributions_replace_the_estimated_share():
    contributions = [RetirementContribution(id="c1", account_id="plan", date=date(2030, 1, 13), by=ContributionBy.YOU,
                                            source="ROTH", amount=120.0)]
    data = DATA.model_copy(update={"retirement_contributions": contributions})
    settings = IncomeSettings(salaries=[Salary(start=date(2030, 1, 1), end=date(2030, 1, 31), annual_gross=24_000)])
    jan15, jan31 = [p for p in apply(data, settings, today=date(2031, 1, 1)).paychecks if p.estimated]
    items = {i.category: i.amount for i in jan15.items}
    assert items["Retirement"] == 120.0 and items["Taxes > Federal"] == 130.0  # 250 deducted, 120 of it retirement
    assert "Retirement" not in {i.category for i in jan31.items}  # nothing contributed that half-month
    assert {i.category: i.amount for i in jan31.items}["Taxes > Federal"] == 250.0
