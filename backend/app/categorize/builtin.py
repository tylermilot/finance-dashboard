"""Generic rules that hold for anyone. Nothing here names a merchant you use."""

from app.categorize.settings import Rule
from app.models import AccountType

_TAKE_HOME = "Take Home"

RULES: list[Rule] = [
    # A payment received on a credit card just moves money from a bank account.
    Rule(
        match=r"PAYMENT|AUTOPAY|AUTO-PMT|THANK YOU|PYMT",
        category="Transfer",
        account_type=AccountType.CREDIT_CARD,
        direction="in",
    ),
    # Venmo to or from your own bank (descriptions from the Venmo parser).
    Rule(match=r"^Venmo transfer (to|from) bank$", category="Transfer"),
]

# Bank category labels (e.g. from a card's transaction export) that map cleanly.
BANK_HINTS: dict[str, str] = {
    "Groceries": f"{_TAKE_HOME} > Food > Groceries",
    "Restaurants": f"{_TAKE_HOME} > Food > Eating out",
    "Restaurants/Dining": f"{_TAKE_HOME} > Food > Eating out",
    "Dining": f"{_TAKE_HOME} > Food > Eating out",
    "Gasoline/Fuel": f"{_TAKE_HOME} > Gas and car expenses",
    "Automotive": f"{_TAKE_HOME} > Gas and car expenses",
    "Travel": f"{_TAKE_HOME} > Vacations",
    "Clothing/Shoes": f"{_TAKE_HOME} > Shopping > Personal",
    "General Merchandise": f"{_TAKE_HOME} > Shopping > Personal",
    "Healthcare/Medical": f"{_TAKE_HOME} > Health > Medical",
}

# Paystub line labels used by common payroll systems.
PAY_ITEMS: list[Rule] = [
    Rule(match=r"^(Regular|Salary|Overtime|OT|Holiday|PTO|Vacation|Sick)\b", category="Income"),
    Rule(match=r"Bonus", category="Bonus"),
    Rule(match=r"^(Fed|Federal)\b.*(W/H|Withholding|Income Tax)|^FITW", category="Taxes > Federal"),
    Rule(match=r"Social Sec|OASDI|^SS\b", category="Taxes > Social Security"),
    Rule(match=r"Medicare", category="Taxes > Medicare"),
    Rule(match=r"^[A-Z]{2} (W/H|Withholding|Income Tax)|State", category="Taxes > State"),
    Rule(match=r"Medical|Dental|Vision|Health", category="Health Insurance"),
    Rule(match=r"401\(?K|403\(?B|Roth|Retirement|Pension", category="Retirement"),
]
