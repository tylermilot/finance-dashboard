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

# Plaid's categories for live transactions; the longest one that starts the label wins. Left out, so they
# wait for you: pay, transfers between people, and anything too vague to guess.
_PLAID_HINTS: dict[str, str] = {
    "BANK_FEES_": f"{_TAKE_HOME} > Fees and interest",
    "ENTERTAINMENT_": f"{_TAKE_HOME} > Entertainment",
    "ENTERTAINMENT_CASINOS_AND_GAMBLING": f"{_TAKE_HOME} > Entertainment > Gambling",
    "ENTERTAINMENT_VIDEO_GAMES": f"{_TAKE_HOME} > Entertainment > Video games",
    "FOOD_AND_DRINK_": f"{_TAKE_HOME} > Food > Eating out",
    "FOOD_AND_DRINK_GROCERIES": f"{_TAKE_HOME} > Food > Groceries",
    "GENERAL_MERCHANDISE_": f"{_TAKE_HOME} > Shopping > Personal",
    "GENERAL_SERVICES_AUTOMOTIVE": f"{_TAKE_HOME} > Gas and car expenses",
    "INCOME_INTEREST_EARNED": "Income > Interest",
    "LOAN_PAYMENTS_CREDIT_CARD_PAYMENT": "Transfer",
    "LOAN_PAYMENTS_STUDENT_LOAN_PAYMENT": f"{_TAKE_HOME} > Loans > Student loans",
    "MEDICAL_": f"{_TAKE_HOME} > Health > Medical",
    "PERSONAL_CARE_": f"{_TAKE_HOME} > Health > Personal care",
    "PERSONAL_CARE_GYMS_AND_FITNESS_CENTERS": f"{_TAKE_HOME} > Health > Gym",
    "RENT_AND_UTILITIES_": f"{_TAKE_HOME} > Home > Utilities",
    "RENT_AND_UTILITIES_INTERNET_AND_CABLE": f"{_TAKE_HOME} > Home > Internet",
    "RENT_AND_UTILITIES_RENT": f"{_TAKE_HOME} > Home > Rent",
    "TRANSPORTATION_": f"{_TAKE_HOME} > Vacations > Transportation",
    "TRANSPORTATION_GAS": f"{_TAKE_HOME} > Gas and car expenses",
    "TRANSPORTATION_PARKING": f"{_TAKE_HOME} > Gas and car expenses",
    "TRANSPORTATION_TOLLS": f"{_TAKE_HOME} > Gas and car expenses",
    "TRAVEL_": f"{_TAKE_HOME} > Vacations",
}


def bank_hint(label: str | None) -> str | None:
    if label is None:
        return None
    if label in BANK_HINTS:
        return BANK_HINTS[label]
    best = max((p for p in _PLAID_HINTS if label.startswith(p)), key=len, default=None)
    return _PLAID_HINTS[best] if best else None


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
