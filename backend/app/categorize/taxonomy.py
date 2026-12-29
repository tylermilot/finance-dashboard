"""The category tree. A category is a path like "Take Home > Food > Groceries".

Earning: money coming in. Spending: Taxes, Retirement and Health Insurance come
out of the paycheck; everything paid from take-home pay sits under Take Home.
Plain Income is your pay. Its subcategories are income from anywhere else.
Transfer is not spending: card payments and moves between your own accounts.
"""

SEP = " > "

INCOME = "Income"
BONUS = "Bonus"
TRANSFER = "Transfer"

_TREE: dict[str, dict] = {
    INCOME: {"Checks": {}, "Interest": {}, "Rewards": {}},
    BONUS: {},
    "Taxes": {"Federal": {}, "State": {}, "Social Security": {}, "Medicare": {}},
    "Retirement": {},
    "Health Insurance": {},
    "Take Home": {
        "Loans": {"Student loans": {}},
        "Home": {"Rent": {}, "Utilities": {}, "Internet": {}},
        "Food": {"Groceries": {}, "Eating out": {}},
        "Shopping": {"Gifts": {}, "Personal": {}},
        "Vacations": {"Transportation": {}},
        "Health": {"Medical": {}, "Gym": {}, "Personal care": {}},
        "Gas and car expenses": {},
        "Entertainment": {"Golf": {}, "Subscriptions": {}, "Movies": {}, "Video games": {}, "Gambling": {}},
        "Fees and interest": {},
        "Savings": {},
        "Investments": {"Retirement investments": {}, "Stock investments": {}, "Crypto investments": {}},
    },
    TRANSFER: {},
}

EARNING = frozenset({INCOME, BONUS})
NOT_SPENDING = frozenset({INCOME, BONUS, TRANSFER})


def _paths(tree: dict, prefix: str = "") -> list[str]:
    out = []
    for name, children in tree.items():
        path = f"{prefix}{SEP}{name}" if prefix else name
        out.append(path)
        out += _paths(children, path)
    return out


CATEGORIES: tuple[str, ...] = tuple(_paths(_TREE))


def top(category: str) -> str:
    return category.split(SEP, 1)[0]


def is_spending(category: str) -> bool:
    return top(category) not in NOT_SPENDING


def validate(category: str) -> str:
    if category not in CATEGORIES:
        raise ValueError(f"unknown category {category!r}; choose one of: {', '.join(CATEGORIES)}")
    return category
