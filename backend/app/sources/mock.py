"""Made-up but realistic data, so the dashboard can be shown without real finances."""

from datetime import date

from app.credit_file import CreditFile, CreditScore
from app.loans import Loan, LoanBalance
from app.models import (
    Account, AccountType, BalanceSnapshot, ContributionBy, Holding, HoldingKind, Paycheck, PayItem, PayItemKind,
    RetirementContribution, Transaction,
)
from app.subscriptions import Subscription

_AS_OF = date(2026, 11, 30)

_ACCOUNTS: list[tuple[Account, float]] = [
    (Account(id="mock-checking", name="Everyday Checking", institution="Maple Credit Union", type=AccountType.CHECKING), 4_210.55),
    (Account(id="mock-hysa", name="High Yield Savings", institution="Harbor Bank", type=AccountType.SAVINGS), 18_750.00),
    (Account(id="mock-brokerage", name="Individual Brokerage", institution="Summit Investments", type=AccountType.BROKERAGE), 32_480.12),
    (Account(id="mock-roth", name="Roth IRA", institution="Summit Investments", type=AccountType.RETIREMENT), 21_905.40),
    (Account(id="mock-401k", name="Employer 401(k)", institution="Summit Investments", type=AccountType.RETIREMENT), 47_330.87),
    (Account(id="mock-crypto", name="Crypto Wallet", institution="Coinvault", type=AccountType.CRYPTO), 2_115.09),
    (Account(id="mock-travel-card", name="Travel Rewards Card", institution="Northstar Card", type=AccountType.CREDIT_CARD), 1_842.33),
    (Account(id="mock-cashback-card", name="Cash Back Card", institution="Pinecone Bank", type=AccountType.CREDIT_CARD), 612.78),
    (Account(id="mock-auto-loan", name="Auto Loan", institution="Maple Credit Union", type=AccountType.LOAN), 9_480.00),
    (Account(id="mock-student-loan", name="Student Loan", institution="Sample Loan Servicer", type=AccountType.LOAN), 6_350.00),
]
_LIMITS = {"mock-travel-card": 12_000.00, "mock-cashback-card": 5_000.00}
# Bought with a card; the rest is paid from checking.
_ON_CARD = {
    "SAMPLE MARKET": "mock-travel-card", "SAMPLE BISTRO": "mock-travel-card", "SAMPLE FUEL": "mock-travel-card",
    "SAMPLE PHONE PLAN YEARLY": "mock-cashback-card",
}
_CREDIT = CreditFile(
    scores=[
        CreditScore(date=date(2026, 5, 20), score=712, model="FICO 8", source="Pinecone Bank app"),
        CreditScore(date=date(2026, 11, 20), score=728, model="FICO 8", source="Pinecone Bank app",
                    on_time_percent=100, inquiries=1),
    ],
    opened={"mock-travel-card": date(2021, 4, 10), "mock-cashback-card": date(2024, 9, 3)},
)
_LOANS = [
    Loan(id="mock-auto-loan", name="Auto Loan", lender="Maple Credit Union", match="SAMPLE AUTO LOAN", original=18_000.00,
         rate=5.4, payment=310.00, balances=[LoanBalance(date=_AS_OF, balance=9_480.00)]),
    Loan(id="mock-student-loan", name="Student Loan", lender="Sample Loan Servicer", match="SAMPLE STUDENT LOAN",
         original=14_500.00, rate=4.5, payment=180.00, balances=[LoanBalance(date=_AS_OF, balance=6_350.00)]),
]


_TH = "Take Home"
# (category, description, base monthly amount spent, how much it swings month to month)
_MONTHLY: list[tuple[str, str, float, float]] = [
    (f"{_TH} > Home > Rent", "SAMPLE APARTMENTS RENT", 1_650.00, 0),
    (f"{_TH} > Home > Utilities", "SAMPLE POWER CO", 95.00, 35),
    (f"{_TH} > Home > Internet", "SAMPLE FIBER INTERNET", 70.00, 0),
    (f"{_TH} > Food > Groceries", "SAMPLE MARKET", 420.00, 90),
    (f"{_TH} > Food > Eating out", "SAMPLE BISTRO", 260.00, 120),
    (f"{_TH} > Gas and car expenses", "SAMPLE FUEL", 150.00, 50),
    (f"{_TH} > Vacations > Transportation", "SAMPLE RIDESHARE", 40.00, 30),
    (f"{_TH} > Shopping > Personal", "SAMPLE OUTFITTERS", 180.00, 140),
    (f"{_TH} > Entertainment > Golf", "SAMPLE GOLF CLUB", 120.00, 100),
    (f"{_TH} > Health > Gym", "SAMPLE FITNESS", 45.00, 0),
    (f"{_TH} > Entertainment > Movies", "SAMPLE CINEMA", 45.00, 30),
    (f"{_TH} > Entertainment", "SAMPLE CONCERT HALL", 70.00, 60),
    (f"{_TH} > Entertainment > Video games", "SAMPLE GAME STORE", 25.00, 25),
    (f"{_TH} > Entertainment > Subscriptions", "SAMPLE STREAMING", 32.00, 0),
    (f"{_TH} > Investments > Retirement investments", "TRANSFER TO SAMPLE IRA", 350.00, 0),
    (f"{_TH} > Investments > Stock investments", "TRANSFER TO SAMPLE BROKERAGE", 250.00, 0),
    (f"{_TH} > Loans", "SAMPLE AUTO LOAN PAYMENT", 310.00, 0),
    (f"{_TH} > Loans > Student loans", "SAMPLE STUDENT LOAN SERVICER", 180.00, 0),
]
# Occasional spending: (month number in the series, category, description, amount)
_ONE_OFF: list[tuple[int, str, str, float]] = [
    (3, f"{_TH} > Vacations", "SAMPLE AIRLINES", 640.00),
    (4, f"{_TH} > Vacations", "SAMPLE BEACH HOTEL", 820.00),
    (11, f"{_TH} > Shopping > Gifts", "SAMPLE GIFT SHOP", 380.00),
    (14, f"{_TH} > Health > Medical", "SAMPLE CLINIC", 145.00),
    (16, f"{_TH} > Vacations", "SAMPLE MOUNTAIN LODGE", 1_150.00),
    (21, f"{_TH} > Health > Personal care", "SAMPLE BARBERSHOP", 35.00),
    (22, f"{_TH} > Shopping > Gifts", "SAMPLE TOY STORE", 260.00),
    (2, f"{_TH} > Home > Internet", "SAMPLE PHONE PLAN YEARLY", 240.00),
    (14, f"{_TH} > Home > Internet", "SAMPLE PHONE PLAN YEARLY", 264.00),
    *((i, f"{_TH} > Entertainment > Subscriptions", "SAMPLE MUSIC", 10.99) for i in range(1, 9)),
]
_SUBSCRIPTIONS = [
    Subscription(name="Streaming", match="SAMPLE STREAMING"),
    Subscription(name="Home internet", match="SAMPLE FIBER"),
    Subscription(name="Gym", match="SAMPLE FITNESS"),
    Subscription(name="Phone", match="SAMPLE PHONE", every="year"),
    Subscription(name="Music", match="SAMPLE MUSIC"),
]
_START = (2025, 1)
_MONTHS = 23  # Jan 2025 through Nov 2026


def _month(i: int) -> tuple[int, int]:
    y, m = divmod(_START[1] - 1 + i, 12)
    return _START[0] + y, m + 1


# Made-up investing: (account, first deposit, monthly deposit after that).
_INVESTING = (("mock-brokerage", 22_000.00, 250.00), ("mock-roth", 10_000.00, 350.00), ("mock-crypto", 2_500.00, 0.00))
_OWN_401K = 30_000.00


def _investment_deposits() -> list[Transaction]:
    out = []
    for account, first, monthly in _INVESTING:
        for i in range(_MONTHS):
            amount = monthly + (first if i == 0 else 0)
            if amount:
                out.append(Transaction(id=f"mock-{account}-{i}", account_id=account, date=date(*_month(i), 14),
                                       description="SAMPLE DEPOSIT", amount=amount, category="Transfer", category_source="rule"))
    return out


def _investment_history() -> list[BalanceSnapshot]:
    """Month-end values that wander from the first deposit to the account's balance today."""
    final = {a.id: balance for a, balance in _ACCOUNTS}
    out = []
    for account, first, monthly in _INVESTING[:2]:
        gain = final[account] - first - monthly * _MONTHS
        for i in range(_MONTHS - 1):  # the last month is today's balance
            wobble = ((i * 5) % 7 - 3) * 0.06  # deterministic
            value = first + monthly * (i + 1) + gain * ((i + 1) / _MONTHS + wobble)
            out.append(BalanceSnapshot(account_id=account, date=date(*_month(i), 28), balance=round(value, 2)))
    # The 401(k) sends quarterly statements; it climbs from its opening amount.
    for q, i in enumerate(range(2, _MONTHS - 1, 3), start=1):
        value = _OWN_401K + (final["mock-401k"] - _OWN_401K) * q / 8
        out.append(BalanceSnapshot(account_id="mock-401k", date=date(*_month(i), 28), balance=round(value, 2)))
    return out


# What the mock accounts hold: (symbol, name, kind, part of the value, part of the cost, first price, yield).
_HELD: dict[str, list[tuple[str, str, HoldingKind, float, float, float, float]]] = {
    "mock-brokerage": [
        ("SMPLX", "Sample Total Market Index Fund", HoldingKind.FUND, 0.46, 0.45, 120.00, 0.011),
        ("SMGRO", "Sample Growth ETF", HoldingKind.ETF, 0.24, 0.22, 85.00, 0.004),
        ("ACMEQ", "Acme Rockets Inc", HoldingKind.STOCK, 0.17, 0.12, 210.00, 0.0),
        ("SODAQ", "Sample Soda Co", HoldingKind.STOCK, 0.12, 0.20, 64.00, 0.031),
    ],
    "mock-roth": [
        ("SMTGT", "Sample Target Date Fund", HoldingKind.FUND, 0.80, 0.78, 18.00, 0.018),
        ("SMBND", "Sample Bond Index Fund", HoldingKind.FUND, 0.19, 0.21, 10.00, 0.034),
    ],
}
# Accounts whose statements give no cost: (symbol, name, kind, part of the value, price).
_HELD_NO_COST: dict[str, list[tuple[str, str, HoldingKind, float, float]]] = {
    "mock-401k": [
        ("SMP 500 IDX", "Sample 500 Index Trust", HoldingKind.FUND, 0.60, 24.00),
        ("SMP INTL EQ", "Sample International Trust", HoldingKind.FUND, 0.25, 15.50),
        ("SMP BOND TR", "Sample Bond Trust", HoldingKind.FUND, 0.15, 11.25),
    ],
    "mock-crypto": [
        ("BTC", "Bitcoin", HoldingKind.CRYPTO, 0.70, 60_000.00),
        ("ETH", "Ethereum", HoldingKind.CRYPTO, 0.30, 2_000.00),
    ],
}


def _holdings() -> list[Holding]:
    """Always adding up to the account's balance; where costs are known, the rest is cash."""
    final = {a.id: balance for a, balance in _ACCOUNTS}
    out = []
    for account, first, monthly in _INVESTING:
        balances = [b for b in _investment_history() if b.account_id == account]
        balances.append(BalanceSnapshot(account_id=account, date=_AS_OF, balance=final[account]))
        for i, b in enumerate(balances if account in _HELD else []):
            put_in = first + monthly * (i + 1)
            left = b.balance
            for symbol, name, kind, value_part, cost_part, first_price, dividend in _HELD[account]:
                value, cost = round(b.balance * value_part, 2), round(put_in * cost_part, 2)
                quantity = round(cost / first_price, 3)
                left -= value
                out.append(Holding(account_id=account, date=b.date, symbol=symbol, name=name, kind=kind, quantity=quantity,
                                   price=round(value / quantity, 4), value=value, cost=cost, yearly_income=round(value * dividend, 2)))
            cash = round(left, 2)
            out.append(Holding(account_id=account, date=b.date, symbol="CASHX", name="Sample Money Market",
                               kind=HoldingKind.CASH, quantity=cash, price=1.0, value=cash, yearly_income=round(cash * 0.035, 2)))
    for account, held in _HELD_NO_COST.items():
        for symbol, name, kind, part, price in held:
            value = final[account] * part
            out.append(Holding(account_id=account, date=_AS_OF, symbol=symbol, name=name, kind=kind,
                               quantity=value / price, price=price, value=value))
    return out


def _transactions() -> list[Transaction]:
    out = _investment_deposits()
    for i in range(_MONTHS):
        year, month = _month(i)
        for n, (category, description, base, swing) in enumerate(_MONTHLY):
            wobble = ((i * 7 + n * 3) % 11 - 5) / 5  # deterministic, between -1 and 1
            out.append(_txn(len(out), date(year, month, 1 + (n * 2) % 27), description, -(base + swing * wobble), category,
                            _ON_CARD.get(description, "mock-checking")))
        out.append(_txn(len(out), date(year, month, 15), "SAMPLE EMPLOYER PAYROLL", 2_600.00, "Income"))
        out.append(_txn(len(out), date(year, month, 28), "SAMPLE SAVINGS INTEREST", 18.00, "Income > Interest"))
        out.append(_txn(len(out), date(year, month, 20), "SAMPLE CARD AUTOPAY", 1_200.00, "Transfer", "mock-travel-card"))
        if i % 5 == 2:
            out.append(_txn(len(out), date(year, month, 22), "SAMPLE MYSTERY SHOP", -48.00, None))
    for i, category, description, amount in _ONE_OFF:
        year, month = _month(i)
        out.append(_txn(len(out), date(year, month, 18), description, -amount, category, _ON_CARD.get(description, "mock-checking")))
    return out


def _txn(n: int, day: date, description: str, amount: float, category: str | None, account: str = "mock-checking"):
    return Transaction(id=f"mock-{n}", account_id=account, date=day, description=description,
                       amount=round(amount, 2), category=category, category_source="rule" if category else None)


# A made-up paystub, paid twice a month: (kind, label, category, amount).
_PAY_ITEMS: list[tuple[PayItemKind, str, str, float]] = [
    (PayItemKind.EARNING, "Regular", "Income", 2_900.00),
    (PayItemKind.PRE_TAX, "401K", "Retirement", 174.00),
    (PayItemKind.PRE_TAX, "Medical", "Health Insurance", 68.00),
    (PayItemKind.TAX, "Fed W/H", "Taxes > Federal", 330.00),
    (PayItemKind.TAX, "ZZ W/H", "Taxes > State", 128.00),
    (PayItemKind.TAX, "Social Security", "Taxes > Social Security", 180.00),
    (PayItemKind.TAX, "Medicare", "Taxes > Medicare", 42.00),
]


def _paychecks() -> list[Paycheck]:
    out = []
    gross = sum(a for k, _, _, a in _PAY_ITEMS if k is PayItemKind.EARNING)
    net = gross - sum(a for k, _, _, a in _PAY_ITEMS if k is not PayItemKind.EARNING)
    for i in range(_MONTHS):
        year, month = _month(i)
        for start, end in ((1, 15), (16, 28)):
            out.append(Paycheck(
                id=f"mock-pay-{year}-{month}-{start}", pay_date=date(year, month, end),
                period_start=date(year, month, start), period_end=date(year, month, end),
                gross=gross, net=round(net, 2),
                items=[PayItem(kind=k, label=label, amount=a, category=c) for k, label, c, a in _PAY_ITEMS],
            ))
    return out


class MockDataSource:
    def accounts(self) -> list[Account]:
        return [account for account, _ in _ACCOUNTS]

    def balances(self) -> list[BalanceSnapshot]:
        return [
            BalanceSnapshot(account_id=account.id, date=_AS_OF, balance=balance, credit_limit=_LIMITS.get(account.id))
            for account, balance in _ACCOUNTS
        ] + _investment_history()

    def transactions(self) -> list[Transaction]:
        return _transactions()

    def paychecks(self) -> list[Paycheck]:
        return _paychecks()

    def retirement_contributions(self) -> list[RetirementContribution]:
        # Your own contributions as one opening amount, and a yearly employer match each February.
        return [
            RetirementContribution(id="mock-own", account_id="mock-401k", date=date(2024, 12, 31),
                                   by=ContributionBy.YOU, source="PRE-TAX", amount=_OWN_401K),
        ] + [
            RetirementContribution(id=f"mock-match-{y}", account_id="mock-401k", date=date(y, 2, 14),
                                   by=ContributionBy.EMPLOYER, source="EMPLOYER MATCH", amount=amount)
            for y, amount in ((2025, 3_480.00), (2026, 3_620.00))
        ]

    def holdings(self) -> list[Holding]:
        return _holdings()

    def subscriptions(self) -> list[Subscription]:
        return _SUBSCRIPTIONS

    def credit(self) -> CreditFile:
        return _CREDIT

    def loans(self) -> list[Loan]:
        return _LOANS
