"""Sort money moved into investment accounts by the kind of account it landed in.

A bank statement only says the money went to a broker. The investment account's
own statement shows the deposit, so an outflow from a bank account is matched to
a deposit of the same amount within a few days:

  retirement account (IRA)  -> Take Home > Investments > Retirement investments
  brokerage account         -> Take Home > Investments > Stock investments
  crypto account            -> Take Home > Investments > Crypto investments

The deposit itself becomes a Transfer, so the money counts once. Categories you
chose by hand are never changed, and neither are transfers with no match (e.g.
when the investment statement is not out yet).
"""

from datetime import timedelta

from app.categorize import taxonomy
from app.models import AccountType, FinanceData, Transaction

INVESTMENTS = "Take Home > Investments"
_BY_TYPE = {
    AccountType.RETIREMENT: f"{INVESTMENTS} > Retirement investments",
    AccountType.BROKERAGE: f"{INVESTMENTS} > Stock investments",
    AccountType.CRYPTO: f"{INVESTMENTS} > Crypto investments",
}
_BANK = (AccountType.CHECKING, AccountType.SAVINGS)
_MAX_DAYS = timedelta(days=5)


def _could_be_investment(t: Transaction) -> bool:
    """Not already known to be something else, like rent of the same amount."""
    return t.category_source != "manual" and (
        t.category in (None, taxonomy.TRANSFER, "Take Home > Savings") or t.category.startswith(INVESTMENTS)
    )


def match_investments(data: FinanceData) -> list[Transaction]:
    types = {a.id: a.type for a in data.accounts}
    outflows = [t for t in data.transactions
                if t.amount < 0 and types.get(t.account_id) in _BANK and _could_be_investment(t)]
    deposits = sorted((t for t in data.transactions if t.amount > 0 and types.get(t.account_id) in _BY_TYPE),
                      key=lambda t: t.date)
    chosen: dict[str, str] = {}
    for d in deposits:
        close = [t for t in outflows if t.id not in chosen and abs(t.amount + d.amount) < 0.005
                 and abs(t.date - d.date) <= _MAX_DAYS]
        if not close:
            continue
        # Same amount, nearest day; prefer one your rules already call an investment.
        best = min(close, key=lambda t: (abs(t.date - d.date), not (t.category or "").startswith(INVESTMENTS)))
        chosen[best.id] = _BY_TYPE[types[d.account_id]]
        if d.category_source != "manual":
            chosen[d.id] = taxonomy.TRANSFER
    return [
        t.model_copy(update={"category": chosen[t.id], "category_source": "matched"}) if t.id in chosen else t
        for t in data.transactions
    ]
