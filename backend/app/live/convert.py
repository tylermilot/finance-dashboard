"""Plaid's answers as this app's models.

Plaid's amounts are positive when money leaves the account; ours are negative. Transactions still
pending are left out: their amount can change, and they come back under a new id once posted.
"""

import re
from datetime import date

from app.live.file import LiveAccount
from app.models import (
    AccountType, BalanceSnapshot, ContributionBy, Holding, HoldingKind, RetirementContribution, Transaction,
)

ID_PREFIX = "plaid-"

_CRYPTO = {"crypto exchange", "non-custodial wallet"}
_TAXED_INVESTMENTS = {"brokerage", "cash isa", "isa", "non-taxable brokerage account", "mutual fund", "stock plan", "trust",
                      "ugma", "utma", "gic", "other", "", "education savings account", "529"}
_CHECKING = {"checking", "paypal", "prepaid", "cash management", "ebt", ""}

_COINS = {"BTC", "ETH", "CUR:BTC", "CUR:ETH"}
_KINDS = {
    "equity": HoldingKind.STOCK,
    "etf": HoldingKind.ETF, "mutual fund": HoldingKind.FUND,
}
# Investment activity that is money moving in or out; trades, dividends and fees are not.
_MOVES = {"contribution", "deposit", "withdrawal", "distribution"}
_GAIN = re.compile(r"gain|loss", re.I)


def account_type(kind: str, subtype: str | None) -> AccountType:
    subtype = subtype or ""
    if kind == "credit":
        return AccountType.CREDIT_CARD
    if kind == "loan":
        return AccountType.LOAN
    if kind == "depository":
        return AccountType.CHECKING if subtype in _CHECKING else AccountType.SAVINGS
    if subtype in _CRYPTO:
        return AccountType.CRYPTO
    return AccountType.BROKERAGE if subtype in _TAXED_INVESTMENTS else AccountType.RETIREMENT


def account(raw: dict, institution: str) -> LiveAccount:
    # Brokers' official names can be as vague as "Investment".
    name = raw["name"] if raw["type"] == "investment" else raw.get("official_name") or raw["name"]
    return LiveAccount(
        id=raw["account_id"], name=name, institution=institution,
        type=account_type(raw["type"], raw.get("subtype")), mask=raw.get("mask"),
    )


def balance(raw: dict, today: date) -> BalanceSnapshot | None:
    current = raw["balances"].get("current")
    if current is None:
        return None
    limit = raw["balances"].get("limit") if raw["type"] == "credit" else None
    return BalanceSnapshot(account_id=raw["account_id"], date=today, balance=current, credit_limit=limit)


def transaction(raw: dict) -> Transaction | None:
    """date is the day it posted, which is what decides if a statement already has it."""
    if raw.get("pending"):
        return None
    description = raw.get("original_description") or raw["name"]
    return Transaction(
        id=ID_PREFIX + raw["transaction_id"], account_id=raw["account_id"], date=raw["date"],
        description=" ".join(description.split()), amount=round(-raw["amount"], 2) + 0.0,
        bank_category=(raw.get("personal_finance_category") or {}).get("detailed"),
    )


def money_moved(raw: dict, institution: str) -> Transaction | None:
    """A deposit into or withdrawal from an investment account; None for anything else.

    Brokers also file gains and losses under deposit and withdrawal, so those are told apart by name.
    """
    subtype = raw.get("subtype") or ""
    if raw["type"] not in ("cash", "transfer") or subtype not in _MOVES or _GAIN.search(raw.get("name") or ""):
        return None
    return Transaction(
        id=ID_PREFIX + raw["investment_transaction_id"], account_id=raw["account_id"], date=raw["date"],
        description=f"{institution} {subtype}", amount=round(-raw["amount"], 2) + 0.0,
    )


def plan_contribution(raw: dict) -> RetirementContribution | None:
    """Money a workplace plan put straight into a fund, which is listed as a purchase of it.

    Plaid doesn't say who paid it, so it counts as yours until the plan's own export says otherwise.
    """
    if raw["type"] != "buy" or raw.get("subtype") != "contribution":
        return None
    return RetirementContribution(
        id=ID_PREFIX + raw["investment_transaction_id"], account_id=raw["account_id"], date=raw["date"],
        by=ContributionBy.YOU, source="contribution", amount=round(abs(raw["amount"]), 2),
    )


def holding(raw: dict, security: dict, today: date) -> Holding:
    name = security.get("name") or security.get("ticker_symbol") or "Unknown"
    kind = security.get("type") or ""
    # Plaid can call a coin cash; a money market fund does count as cash.
    crypto = kind == "cryptocurrency" or security.get("ticker_symbol") in _COINS
    cash = not crypto and (security.get("is_cash_equivalent") or kind == "cash")
    return Holding(
        account_id=raw["account_id"], date=today, symbol=security.get("ticker_symbol") or name, name=name,
        kind=HoldingKind.CRYPTO if crypto else HoldingKind.CASH if cash else _KINDS.get(kind, HoldingKind.OTHER),
        quantity=raw["quantity"], price=raw["institution_price"], value=round(raw["institution_value"], 2),
        cost=None if cash or raw.get("cost_basis") is None else round(raw["cost_basis"], 2),
    )
