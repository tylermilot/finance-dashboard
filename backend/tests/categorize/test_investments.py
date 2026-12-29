from datetime import date

from app.categorize import CategorySettings, Rule, categorize
from app.models import Account, AccountType, FinanceData, Transaction

ACCOUNTS = [Account(id=i, name=i, institution="X", type=t) for i, t in (
    ("bank", AccountType.CHECKING), ("ira", AccountType.RETIREMENT), ("stocks", AccountType.BROKERAGE), ("coins", AccountType.CRYPTO))]
RULES = [Rule(match="BROKER", category="Take Home > Investments"), Rule(match="RENT", category="Take Home > Home > Rent")]


def txn(tid: str, account: str, day: int, amount: float, description: str = "TO SAMPLE BROKER") -> Transaction:
    return Transaction(id=tid, account_id=account, date=date(2030, 1, day), description=description, amount=amount)


def run(*transactions, assignments=None) -> dict[str, tuple]:
    settings = CategorySettings(rules=RULES, assignments=assignments or {})
    out = categorize(FinanceData(accounts=ACCOUNTS, transactions=list(transactions)), settings)
    return {t.id: (t.category, t.category_source) for t in out.transactions}


def test_transfers_are_sorted_by_the_account_they_landed_in():
    got = run(
        txn("a", "bank", 10, -500.0), txn("b", "bank", 11, -500.0), txn("c", "bank", 12, -80.0, "TO SAMPLE COINS"),
        txn("A", "ira", 10, 500.0, "contribution"), txn("B", "stocks", 11, 500.0, "deposit"), txn("C", "coins", 10, 80.0, "deposit"),
    )
    assert got["a"] == ("Take Home > Investments > Retirement investments", "matched")
    assert got["b"][0] == "Take Home > Investments > Stock investments"
    assert got["c"][0] == "Take Home > Investments > Crypto investments"
    assert {got[k][0] for k in "ABC"} == {"Transfer"}  # so the money counts once


def test_other_spending_far_dates_and_manual_choices_are_left_alone():
    got = run(
        txn("rent", "bank", 10, -500.0, "RENT"), txn("late", "bank", 20, -500.0), txn("mine", "bank", 10, -500.0),
        txn("A", "ira", 10, 500.0, "contribution"),
        assignments={"mine": "Take Home > Shopping > Gifts"},
    )
    assert got["rent"][0] == "Take Home > Home > Rent"
    assert got["late"] == ("Take Home > Investments", "rule")
    assert got["mine"] == ("Take Home > Shopping > Gifts", "manual")
