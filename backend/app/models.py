"""Core domain models shared by every data source and service."""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel


class AccountType(StrEnum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"
    BROKERAGE = "brokerage"
    RETIREMENT = "retirement"
    CRYPTO = "crypto"
    LOAN = "loan"


LIABILITY_TYPES = {AccountType.CREDIT_CARD, AccountType.LOAN}


class Account(BaseModel):
    id: str
    name: str
    institution: str
    type: AccountType

    @property
    def is_liability(self) -> bool:
        return self.type in LIABILITY_TYPES


class BalanceSnapshot(BaseModel):
    """Balance of one account on one date.

    Liabilities store what is owed as a positive number.
    """

    account_id: str
    date: date
    balance: float
    # A credit card's limit, when its statement prints one.
    credit_limit: float | None = None


class Transaction(BaseModel):
    """One line on a statement.

    amount is signed from the account holder's view: positive is money in,
    negative is money out.
    """

    id: str
    account_id: str
    date: date
    description: str
    amount: float
    # A path from app.categorize.taxonomy, e.g. "Take Home > Food > Groceries".
    category: str | None = None
    # How category was chosen: manual, rule, builtin, hint or matched (see app.categorize).
    category_source: str | None = None
    # The bank's own category label, when the source has one; a hint for categorizing.
    bank_category: str | None = None


class PayItemKind(StrEnum):
    EARNING = "earning"
    TAXABLE_BENEFIT = "taxable_benefit"  # taxed as income but never paid out (e.g. employer-paid life insurance)
    PRE_TAX = "pre_tax"
    TAX = "tax"
    POST_TAX = "post_tax"


class PayItem(BaseModel):
    """One line of a paystub, for this pay period only."""

    kind: PayItemKind
    label: str
    amount: float
    category: str | None = None


class Paycheck(BaseModel):
    """One paystub. gross - pre_tax - tax - post_tax == net."""

    id: str
    pay_date: date
    period_start: date
    period_end: date
    gross: float
    net: float
    items: list[PayItem] = []
    # True when worked out by app.income_estimates, for months with no paystub.
    estimated: bool = False
    # An estimated paycheck whose year adds up to a W-2: only the split between paydays is worked out.
    from_w2: bool = False


class ContributionBy(StrEnum):
    YOU = "you"
    EMPLOYER = "employer"


class RetirementContribution(BaseModel):
    """Money paid into a workplace retirement plan on one day, from one source."""

    id: str
    account_id: str
    date: date
    by: ContributionBy
    # The plan's name for the money type, e.g. "ROTH BASIC" or "EMPLOYER MATCH".
    source: str
    amount: float


class W2(BaseModel):
    """One year's pay from one employer's W-2."""

    year: int
    gross: float
    federal: float
    state: float
    social_security: float
    medicare: float
    health_insurance: float
    retirement_pre_tax: float
    retirement_roth: float


class HoldingKind(StrEnum):
    STOCK = "stock"
    ETF = "etf"
    FUND = "fund"
    CRYPTO = "crypto"
    CASH = "cash"
    OTHER = "other"


class Holding(BaseModel):
    """One investment inside an account, as one statement shows it."""

    account_id: str
    date: date
    symbol: str
    name: str
    kind: HoldingKind
    quantity: float
    price: float
    value: float
    # What was paid for it, reinvested dividends included. None when the statement doesn't say.
    cost: float | None = None
    # The broker's estimate of a year's dividends.
    yearly_income: float = 0.0


class FinanceData(BaseModel):
    """Everything parsed from statements; what the local store saves."""

    accounts: list[Account] = []
    balances: list[BalanceSnapshot] = []
    transactions: list[Transaction] = []
    paychecks: list[Paycheck] = []
    retirement_contributions: list[RetirementContribution] = []
    w2s: list[W2] = []
    holdings: list[Holding] = []
