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
