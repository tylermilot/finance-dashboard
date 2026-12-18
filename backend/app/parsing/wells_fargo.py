"""Wells Fargo credit card statements. Two layouts:

Classic (e.g. the Bilt Mastercard era): credits carry a trailing "-".

    Account Number Ending in 0000
    Previous Balance $ 500.00
    New Balance $20.00
    Statement Closing Date 02/04/2030
    Transaction Summary
    Trans Date Post Date Reference Number Description of Transaction or Credit Amount
    01/10 01/10 1111111 22222AAAA0000BBBB SAMPLE GROCERY SAMPLETOWN ZZ $20.00
    01/20 01/20 F000000AA00CHGDDA AUTOMATIC PAYMENT - THANK YOU $500.00-
    2030 Totals Year-to-Date

Current (e.g. Autograph): separate Credits and Charges columns, plus a
leading "card ending" column. Text extraction cannot tell the columns apart,
so parse_pdf() marks amounts in the Credits column with " CR" first.

    WELLS FARGO AUTOGRAPH VISA SIGNATURE CARD
    Account ending in 0000
    Statement Period 01/05/2030 to 02/04/2030
    Previous Balance $500.00
    = New Balance $20.00
    Transactions
    Card Trans Post Reference Number Description Credits Charges
    0000 01/10 01/10 22222AAAA0000BBBB SAMPLE GROCERY SAMPLETOWN ZZ 20.00
    01/20 01/20 F000000AA00CHGDDA AUTOMATIC PAYMENT - THANK YOU 500.00 CR
    INTEREST CHARGE ON PURCHASES 0.00
    2030 Totals Year-to-Date

Amounts are flipped to the holder's view; rows must add up to
New Balance - Previous Balance.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_lines, pdf_words

INSTITUTION = "Wells Fargo"
CREDIT_MARK = " CR"

_MONEY = r"-?\$ ?[\d,]+\.\d\d"
_CLASSIC_ACCOUNT = re.compile(r"Account Number Ending in (\d{4})")
_CURRENT_ACCOUNT = re.compile(r"Account ending in (\d{4})")
_CLASSIC_CLOSING = re.compile(r"Statement Closing Date (\d\d/\d\d/\d{4})")
_CURRENT_CLOSING = re.compile(r"Statement Period .*?to (\d\d/\d\d/\d{4})")
_PREVIOUS = re.compile(rf"Previous Balance ({_MONEY})")
_CLASSIC_NEW = re.compile(rf"^New Balance ({_MONEY})", re.M)
_CURRENT_NEW = re.compile(rf"^= New Balance ({_MONEY})", re.M)
_PRODUCT = re.compile(r"^WELLS FARGO (.+?) (?:VISA|MASTERCARD)\b", re.M)

_CLASSIC_ROW = re.compile(r"^(\d\d)/(\d\d) \d\d/\d\d (.+?) \$ ?([\d,]+\.\d\d)(-?)$")
_CURRENT_ROW = re.compile(r"^(?:\d{4} )?(\d\d)/(\d\d) \d\d/\d\d (.+?) ([\d,]+\.\d\d)( CR)?$")
_UNDATED_INTEREST = re.compile(r"^(INTEREST CHARGE ON .+?) ([\d,]+\.\d\d)$")
_REFERENCE = re.compile(r"^(?=.*\d)[A-Z0-9]{7,}$")
_ACTIVITY_START = ("Transaction Summary", "Transactions")
_ACTIVITY_END = "Totals Year-to-Date"


def _money(token: str) -> float:
    return parse_money(token.replace("$", "").replace(" ", ""))


def _strip_reference(description: str) -> str:
    """Drop the leading reference-number tokens (up to two)."""
    tokens = description.split()
    for _ in range(2):
        if len(tokens) > 1 and _REFERENCE.match(tokens[0]):
            tokens.pop(0)
    return " ".join(tokens)


def _product_name(text: str) -> str:
    if m := _PRODUCT.search(text):
        return m[1].title()
    return "Bilt Mastercard" if "Bilt" in text else "Credit Card"


def parse_text(text: str) -> ParseResult:
    current = _CURRENT_ACCOUNT.search(text)
    account_match = current or _CLASSIC_ACCOUNT.search(text)
    closing_match = (_CURRENT_CLOSING if current else _CLASSIC_CLOSING).search(text)
    new = (_CURRENT_NEW if current else _CLASSIC_NEW).search(text)
    previous = _PREVIOUS.search(text)
    if not (account_match and closing_match and previous and new):
        raise StatementParseError("missing account, closing date or balances; not a Wells Fargo card statement?")

    closing = datetime.strptime(closing_match[1], "%m/%d/%Y").date()
    account = Account(
        id=f"wellsfargo-cc-{account_match[1]}",
        name=_product_name(text),
        institution=INSTITUTION,
        type=AccountType.CREDIT_CARD,
    )

    def resolve(month: int, day: int) -> date:
        candidate = date(closing.year, month, day)
        return candidate if candidate <= closing else date(closing.year - 1, month, day)

    lines = [" ".join(line.split()) for line in text.splitlines()]
    start = next((i for i, line in enumerate(lines) if line.startswith(_ACTIVITY_START)), None)
    if start is None:
        raise StatementParseError("no transactions section")

    rows: list[tuple[date, str, float]] = []  # bank view: charges +, credits -
    row_pattern = _CURRENT_ROW if current else _CLASSIC_ROW
    for line in lines[start:]:
        if _ACTIVITY_END in line:
            break
        if m := row_pattern.match(line):
            amount = parse_money(m[4])
            if amount == 0:
                continue
            is_credit = bool(m[5])
            rows.append((resolve(int(m[1]), int(m[2])), _strip_reference(m[3]), -amount if is_credit else amount))
        elif (m := _UNDATED_INTEREST.match(line)) and parse_money(m[2]) != 0:
            rows.append((closing, m[1].capitalize(), parse_money(m[2])))

    previous_balance, new_balance = _money(previous[1]), _money(new[1])
    charged = round(sum(amount for _, _, amount in rows), 2)
    moved = round(new_balance - previous_balance, 2)
    if abs(charged - moved) > 0.005:
        raise StatementParseError(f"rows total {charged:.2f}, but balance moved {moved:.2f}")

    transactions = [
        Transaction(
            id=transaction_id(account.id, day, description, round(-amount, 2), seq),
            account_id=account.id,
            date=day,
            description=description,
            amount=round(-amount, 2),
        )
        for seq, (day, description, amount) in enumerate(rows)
    ]
    return ParseResult(
        data=FinanceData(
            accounts=[account],
            balances=[BalanceSnapshot(account_id=account.id, date=closing, balance=new_balance)],
            transactions=transactions,
        )
    )


def _mark_credit_column(path: Path) -> str:
    """Rebuild the text, appending CREDIT_MARK to lines whose amount sits in the Credits column."""
    pages = []
    for lines, words in zip(pdf_lines(path), pdf_words(path)):
        credits_x = max((w["x1"] for w in words if w["text"] == "Credits"), default=None)
        charges_x = max((w["x1"] for w in words if w["text"] == "Charges"), default=None)
        out = []
        for line in lines:
            text = line["text"]
            if (
                credits_x is not None
                and charges_x is not None
                and re.search(r"\d\d/\d\d \d\d/\d\d .* [\d,]+\.\d\d$", text)
                and abs(line["x1"] - credits_x) < abs(line["x1"] - charges_x)
            ):
                text += CREDIT_MARK
            out.append(text)
        pages.append("\n".join(out))
    return "\n".join(pages)


class WellsFargoParser:
    name = "wells_fargo"
    folder = "CreditCardStatements/Wells Fargo Autograph"
    patterns = ("*.pdf",)

    def parse(self, path: Path) -> ParseResult:
        return parse_text(_mark_credit_column(path))
