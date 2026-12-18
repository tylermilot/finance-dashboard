"""Categorization tests. Merchants and ids are made up; this repo is public."""

from datetime import date

import pytest
from pydantic import ValidationError

from app.categorize import CategorySettings, categorize, load, save, taxonomy
from app.categorize.review import merchant_key, needs_review
from app.models import Account, AccountType, FinanceData, Paycheck, PayItem, PayItemKind, Transaction

GROCERY = "Take Home > Food > Groceries"
GYM = "Take Home > Health > Gym"


def txn(tid: str, description: str, amount: float, account: str = "bank-1", bank_category: str | None = None):
    return Transaction(id=tid, account_id=account, date=date(2030, 1, 1), description=description,
                       amount=amount, bank_category=bank_category)


DATA = FinanceData(
    accounts=[
        Account(id="bank-1", name="Checking", institution="Bank", type=AccountType.CHECKING),
        Account(id="card-1", name="Card", institution="Bank", type=AccountType.CREDIT_CARD),
    ],
    transactions=[
        txn("t1", "SAMPLE GROCERY #12 SAMPLETOWN ZZ", -20.0),
        txn("t2", "SAMPLE GYM MONTHLY", -30.0),
        txn("t3", "AUTOPAY PAYMENT - THANK YOU", 500.0, account="card-1"),
        txn("t4", "SAMPLE STORE", -5.0, account="card-1", bank_category="Groceries"),
        txn("t5", "SOMETHING UNKNOWN", -7.0),
        txn("t6", "SAMPLE GYM REFUND", 30.0),
    ],
    paychecks=[
        Paycheck(id="p1", pay_date=date(2030, 1, 15), period_start=date(2030, 1, 1), period_end=date(2030, 1, 15),
                 gross=100.0, net=60.0, items=[
                     PayItem(kind=PayItemKind.EARNING, label="Regular", amount=100.0),
                     PayItem(kind=PayItemKind.TAX, label="Fed W/H", amount=20.0),
                     PayItem(kind=PayItemKind.TAX, label="XX W/H", amount=5.0),
                     PayItem(kind=PayItemKind.PRE_TAX, label="Medical Pretax", amount=10.0),
                     PayItem(kind=PayItemKind.POST_TAX, label="Sample Stock Plan", amount=5.0),
                 ]),
    ],
)

SETTINGS = CategorySettings.model_validate({
    "rules": [
        {"match": "sample grocery", "category": GROCERY},
        {"match": "^SAMPLE GYM", "category": GYM, "direction": "out"},
    ],
    "pay_items": [{"match": "^Sample Stock Plan$", "category": "Take Home > Savings"}],
    "assignments": {"t5": "Take Home > Shopping > Gifts"},
})


def categories(data: FinanceData) -> dict[str, tuple[str | None, str | None]]:
    return {t.id: (t.category, t.category_source) for t in data.transactions}


def test_manual_then_rules_then_builtin_then_hint():
    assert categories(categorize(DATA, SETTINGS)) == {
        "t1": (GROCERY, "rule"),
        "t2": (GYM, "rule"),
        "t3": ("Transfer", "builtin"),
        "t4": (GROCERY, "hint"),
        "t5": ("Take Home > Shopping > Gifts", "manual"),
        "t6": (None, None),  # direction "out" keeps the refund for review
    }


def test_paystub_lines_get_tax_retirement_and_insurance_categories():
    [paycheck] = categorize(DATA, SETTINGS).paychecks
    assert [i.category for i in paycheck.items] == [
        "Income", "Taxes > Federal", "Taxes > State", "Health Insurance", "Take Home > Savings",
    ]


def test_unknown_category_is_rejected():
    with pytest.raises(ValidationError, match="unknown category"):
        CategorySettings.model_validate({"rules": [{"match": "X", "category": "Take Home > Groceries"}]})


def test_settings_round_trip_through_the_local_file(isolated_data_dir):
    save(SETTINGS, isolated_data_dir)
    assert load(isolated_data_dir) == SETTINGS


def test_review_groups_uncategorized_by_merchant():
    data = categorize(DATA, CategorySettings())
    keys = [g.key for g in needs_review(data)]
    assert "SAMPLE GYM MONTHLY" in keys and "SAMPLE GROCERY SAMPLETOWN" in keys
    assert merchant_key("TST* SAMPLE CAFE 123 SAMPLETOWN") == "SAMPLE CAFE SAMPLETOWN"


def test_taxonomy_has_the_paycheck_waterfall():
    assert {taxonomy.top(c) for c in taxonomy.CATEGORIES} == {
        "Income", "Bonus", "Taxes", "Retirement", "Health Insurance", "Take Home", "Transfer",
    }
    assert taxonomy.is_spending(GROCERY) and not taxonomy.is_spending("Transfer")


def test_rules_also_match_text_broken_by_wrapping():
    data = FinanceData(accounts=DATA.accounts, transactions=[txn("w1", "Paid To - Sample Gy m Club Fees", -30.0)])
    settings = CategorySettings.model_validate({"rules": [{"match": "SAMPLEGYMCLUB", "category": GYM}]})
    assert categories(categorize(data, settings)) == {"w1": (GYM, "rule")}
