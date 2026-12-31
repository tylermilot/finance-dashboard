"""Make Venmo's live activity read like its statements (app/parsing/venmo.py), so one set of rules fits both."""

import re
from datetime import timedelta

from app.models import Transaction

_PAYMENT = re.compile(r'^(?P<who>.+?) "(?P<note>.*)"$', re.S)
_TO_BANK = re.compile(r"^(instant|standard) transfer\b", re.I)
_FROM_BANK = re.compile(r"^(instant )?add money\b", re.I)

# A payment and the charge for it on a card or bank account can be this far apart.
_EARLIER, _LATER = timedelta(days=1), timedelta(days=6)


def is_venmo(institution: str) -> bool:
    return institution.lower().startswith("venmo")


def as_on_statement(t: Transaction) -> Transaction:
    if _TO_BANK.search(t.description):
        description = "Venmo transfer to bank"
    elif _FROM_BANK.search(t.description):
        description = "Venmo transfer from bank"
    elif m := _PAYMENT.match(t.description):
        description = f"Venmo {m['who']}: {m['note']}" if m["note"].strip() else f"Venmo {m['who']}"
    else:
        return t
    return t.model_copy(update={"description": description})


def without_paid_elsewhere(payments: list[Transaction], others: list[Transaction]) -> list[Transaction]:
    """Drop payments Venmo charged to a card or bank account, which never touch its balance.

    Live data lists them like any other, so they are told by the charge itself. others: every other account's.
    Until that charge posts, the payment counts here.
    """
    charges = [t for t in others if t.amount < 0 and "venmo" in "".join(t.description.lower().split())]
    out = []
    for p in payments:
        charge = next((c for c in charges if p.amount < 0 and abs(c.amount - p.amount) < 0.005
                       and -_EARLIER <= c.date - p.date <= _LATER), None)
        if charge:
            charges.remove(charge)
        else:
            out.append(p)
    return out
