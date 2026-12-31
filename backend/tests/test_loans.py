"""Loans panel tests. All data is made up; this repo is public."""

from datetime import date

from app.loans import Loan, LoanBalance, load
from app.models import FinanceData, Transaction
from app.services.loans import compute_loans
from app.services.networth import compute_net_worth
from app.sources.mock import MockDataSource
from app.sources.real import RealDataSource


def pay(day: str, description: str = "SAMPLE AUTO LOAN", amount: float = 100.0) -> Transaction:
    return Transaction(id=day + description, account_id="bank", date=date.fromisoformat(day), description=description,
                       amount=-amount, category="Take Home > Loans")


def loan(*balances: tuple[str, float], **options) -> Loan:
    return Loan(id="car", name="Car", lender="X", match="auto loan",
                balances=[LoanBalance(date=date.fromisoformat(d), balance=b) for d, b in balances], **options)


def source(*loans: Loan, transactions=()) -> RealDataSource:
    return RealDataSource(FinanceData(transactions=list(transactions)), loans=list(loans))


def test_open_loan_with_payoff_date():
    got = compute_loans(source(loan(("2030-01-31", 1100.0), ("2030-06-30", 600.0), rate=0),
                               transactions=[pay("2030-05-01"), pay("2030-06-01")]))
    [car] = got.loans
    assert (car.state, car.balance, car.payment, car.paid, car.payments) == ("open", 600.0, 100.0, 200.0, 2)
    assert (car.payoff, car.interest_left) == (date(2030, 12, 30), 0.0)
    assert (got.total, got.monthly) == (600.0, 100.0)


def test_interest_left():
    # 1,000 at 12% a year, 340.03 a month: three payments, the textbook case.
    [car] = compute_loans(source(loan(("2030-01-31", 1000.0), rate=12, payment=340.03))).loans
    assert car.payoff == date(2030, 4, 30) and abs(car.interest_left - 20.07) < 0.02


def test_no_payoff_date_when_the_payment_does_not_cover_the_interest():
    [car] = compute_loans(source(loan(("2030-01-31", 100_000.0), rate=12, payment=500))).loans
    assert car.state == "open" and car.payoff is None


def test_paid_off_and_unknown_do_not_count():
    paid = loan(("2030-01-31", 500.0), ("2030-02-28", 0.0))
    other = Loan(id="other", name="Other", lender="X", match="OTHER LENDER")
    got = compute_loans(source(paid, other, transactions=[pay("2030-03-01", "OTHER LENDER")]))
    assert [(s.id, s.state) for s in got.loans] == [("other", "unknown"), ("car", "paid_off")]
    assert got.total == 0 and got.monthly == 0


def test_loan_payments_with_no_loan_are_listed():
    [found] = compute_loans(source(loan(), transactions=[pay("2030-01-01"), pay("2030-01-02", "SAMPLE LENDER"),
                                                         pay("2030-02-02", "SAMPLE LENDER")])).found
    assert (found.description, found.paid, found.payments, found.last) == ("SAMPLE LENDER", 200.0, 2, date(2030, 2, 2))


def test_newest_balance_counts_as_debt_in_net_worth():
    worth = compute_net_worth(source(loan(("2030-01-31", 1100.0), ("2030-06-30", 600.0))))
    assert (worth.total_liabilities, worth.net_worth) == (600.0, -600.0)


def test_paid_off_loan_is_left_out_of_net_worth():
    assert compute_net_worth(source(loan(("2030-01-31", 1100.0), ("2030-06-30", 0.0)))).groups == []


def test_mock_loans_match_the_mock_accounts():
    got = compute_loans(MockDataSource())
    assert [s.state for s in got.loans] == ["open", "open"] and got.found == []
    group = next(g for g in compute_net_worth(MockDataSource()).groups if g.label == "Loans")
    assert got.total == group.total


def test_load(tmp_path):
    assert load(tmp_path) == []
    (tmp_path / "loans.json").write_text('{"loans": [{"id": "a", "name": "A", "lender": "X"}]}', encoding="utf-8")
    assert load(tmp_path)[0].name == "A"
