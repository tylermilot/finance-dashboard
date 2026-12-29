from datetime import date

from app.income_estimates import Bonus, IncomeSettings, Salary, apply
from app.models import W2, ContributionBy, FinanceData, Paycheck, PayItem, PayItemKind, RetirementContribution, Transaction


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


W2_2029 = W2(year=2029, gross=10_000.0, federal=1000.0, state=400.0, social_security=620.0, medicare=145.0,
             health_insurance=100.0, retirement_pre_tax=100.0, retirement_roth=235.0)


def test_w2_year_adds_up_exactly_and_is_split_by_deposits():
    deposits = [deposit(1, date(2029, 11, 28), 1800.0), deposit(2, date(2029, 12, 13), 1800.0),
                deposit(3, date(2029, 12, 27), 300.0), deposit(4, date(2029, 12, 28), 2100.0)]
    contributions = [RetirementContribution(id="c", account_id="plan", date=date(2029, 12, 13), by=ContributionBy.YOU,
                                            source="ROTH", amount=335.0)]
    data = FinanceData(paychecks=DATA.paychecks, transactions=deposits, retirement_contributions=contributions, w2s=[W2_2029])
    settings = IncomeSettings(salaries=[Salary(start=date(2029, 11, 1), end=date(2030, 1, 15), annual_gross=24_000,
                                               deposits="PaidFromSampleEmployer")])
    out = apply(data, settings, today=date(2031, 1, 1))
    w2 = [p for p in out.paychecks if p.from_w2]
    # No deposit in the first half of November, so no paycheck then.
    assert [p.pay_date for p in w2] == [date(2029, 11, 30), date(2029, 12, 15), date(2029, 12, 31)]
    assert round(sum(p.gross for p in w2), 2) == 10_000.0 and round(sum(p.net for p in w2), 2) == 7400.0
    assert w2[2].net == 2960.0  # 2400 of 6000 deposited, across two deposits
    totals = {}
    for p in w2:
        assert round(p.gross - sum(i.amount for i in p.items[1:]), 2) == p.net
        for i in p.items:
            totals[i.category] = round(totals.get(i.category, 0) + i.amount, 2)
    assert totals["Taxes > Federal"] == 1000.0 and totals["Retirement"] == 335.0
    assert [any(i.category == "Retirement" for i in p.items) for p in w2] == [False, True, False]
    # The salary still covers the year without a W-2.
    assert [p.pay_date for p in out.paychecks if p.estimated and not p.from_w2] == [date(2030, 1, 15)]


def test_paystubs_win_over_a_w2_and_a_w2_needs_no_salary():
    same_year = DATA.model_copy(update={"w2s": [W2_2029.model_copy(update={"year": 2030})]})
    assert not [p for p in apply(same_year, IncomeSettings()).paychecks if p.from_w2]
    alone = apply(FinanceData(w2s=[W2_2029]), IncomeSettings()).paychecks
    assert len(alone) == 24 and round(sum(p.gross for p in alone), 2) == 10_000.0


def test_bonus_is_its_own_paycheck_inside_the_w2_totals():
    deposits = [deposit(1, date(2029, 12, 13), 3000.0), deposit(2, date(2029, 12, 13), 650.0), deposit(3, date(2029, 12, 27), 3000.0)]
    settings = IncomeSettings(
        salaries=[Salary(start=date(2029, 12, 1), end=date(2029, 12, 31), annual_gross=24_000, deposits="PaidFromSampleEmployer")],
        bonuses=[Bonus(date=date(2029, 12, 13), gross=1000.0, net=650.0)])
    paychecks = apply(FinanceData(transactions=deposits, w2s=[W2_2029]), settings, today=date(2031, 1, 1)).paychecks
    bonus, first, second = paychecks
    assert (bonus.gross, bonus.net, bonus.items[0].category, bonus.from_w2) == (1000.0, 650.0, "Bonus", True)
    assert round(sum(i.amount for i in bonus.items[1:]), 2) == 350.0
    assert first.net == second.net  # the bonus deposit is not counted as regular pay too
    assert round(sum(p.gross for p in paychecks), 2) == 10_000.0
    federal = sum(i.amount for p in paychecks for i in p.items if i.category == "Taxes > Federal")
    assert round(federal, 2) == 1000.0


def test_bonus_without_a_w2_and_one_covered_by_a_paystub():
    settings = IncomeSettings(bonuses=[Bonus(date=date(2030, 1, 10), gross=500.0, net=400.0),
                                       Bonus(date=date(2030, 3, 14), gross=500.0, net=400.0)])
    est = [p for p in apply(DATA, settings, today=date(2031, 1, 1)).paychecks if p.estimated]
    assert [p.pay_date for p in est] == [date(2030, 1, 10)]
    assert not est[0].from_w2 and {i.category: i.amount for i in est[0].items} == {"Bonus": 500.0, "Taxes > Federal": 100.0}
