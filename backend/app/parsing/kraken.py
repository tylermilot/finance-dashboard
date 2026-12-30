"""Kraken account statements (kraken-spot-accountstatement-*.pdf).

    Account Statement: Jan 02, 2030 - Mar 31, 2030
    ...
    Portfolio
    Asset Wallet Open Qty Open Price (USD) Open Value (USD) Close Qty Close Price (USD) Close Value (USD) Net Change (USD)
    BTC Spot 0 - 0 0.001 50,000.00 50.0000 +50.0000
    ETH Earn 0.1 1,000.00 100.0000 0.1 1,500.00 150.0000 +50.0000
    Total 100.0000 200.0000 +100.0000
    ...
    Activity
    Date (UTC) Type Asset Wallet Amount Price (USD) Fee (USD) Value (USD) Reference
    2030-01-03 Spot                          <- each row spans three lines
    Deposit USD 100.0000 1 0 100.0000 REF000
    21:29:44 Main

Balances: the portfolio's USD value at the start and end of the period; asset
values must add up to the Total row. Holdings: each asset at the end of the
period, its wallets added together; the statement gives no cost. Transactions: only USD deposits and
withdrawals, money moving between Kraken and a bank. Trades, rewards and
bonuses stay inside the account and show up in its value.

You pick the period when downloading, so statements can overlap. Each deposit's
id comes from Kraken's own reference, so it counts once.
"""

import re
from datetime import date, datetime
from pathlib import Path

from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Holding, HoldingKind, Transaction
from app.parsing.base import ParseResult, StatementParseError, parse_money, transaction_id
from app.parsing.pdf import pdf_text

INSTITUTION = "Kraken"
ACCOUNT_ID = "kraken-crypto"

_NUM = r"[+-]?[\d,]+(?:\.\d+)?"
_PERIOD = re.compile(r"^Account Statement: (\w{3} \d\d, \d{4}) - (\w{3} \d\d, \d{4})$", re.M)
_PORTFOLIO_HEADER = "Asset Wallet Open Qty Open Price (USD) Open Value (USD) Close Qty Close Price (USD) Close Value (USD) Net Change (USD)"
_ASSET_ROW = re.compile(rf"^([A-Z0-9.]+) \w+ {_NUM} (?:{_NUM}|-) ({_NUM}) ({_NUM}) (?:{_NUM}|-) ({_NUM}) (?:{_NUM}|-)$")
_TOTAL = re.compile(rf"^Total ({_NUM}) ({_NUM}) (?:{_NUM}|-)$")
_ROW_DATE = re.compile(r"^(\d{4}-\d\d-\d\d) ")
_CASH_MOVE = re.compile(rf"^(Deposit|Withdrawal) USD ({_NUM}) {_NUM} {_NUM} {_NUM} (\S+)$")


# Common coins; any other is shown by its symbol.
_NAMES = {
    "ADA": "Cardano", "AVAX": "Avalanche", "BCH": "Bitcoin Cash", "BTC": "Bitcoin", "DOGE": "Dogecoin", "DOT": "Polkadot",
    "ETH": "Ethereum", "LINK": "Chainlink", "LTC": "Litecoin", "SOL": "Solana", "TRX": "Tron", "XLM": "Stellar",
    "DAI": "Dai", "PYUSD": "PayPal USD", "USD": "US dollars", "USDC": "USD Coin", "USDG": "Global Dollar", "USDT": "Tether",
}
_CASH = {"DAI", "PYUSD", "USD", "USDC", "USDG", "USDT"}


def _num(token: str) -> float:
    return parse_money(token.replace("+", ""))


def _date(text: str) -> date:
    return datetime.strptime(text, "%b %d, %Y").date()


def parse_text(text: str) -> ParseResult:
    period = _PERIOD.search(text)
    if not period:
        raise StatementParseError("missing statement period; not a Kraken account statement?")
    opening, closing = _date(period[1]), _date(period[2])
    lines = [" ".join(line.split()) for line in text.splitlines()]

    try:
        start = lines.index(_PORTFOLIO_HEADER)
    except ValueError:
        raise StatementParseError("no portfolio table") from None
    open_sum = close_sum = 0.0
    assets: dict[str, tuple[float, float]] = {}  # symbol -> quantity, value
    total = None
    for line in lines[start + 1 :]:
        if total := _TOTAL.match(line):
            break
        if row := _ASSET_ROW.match(line):
            open_sum += _num(row[2])
            close_sum += _num(row[4])
            quantity, value = assets.get(row[1], (0.0, 0.0))
            assets[row[1]] = quantity + _num(row[3]), value + _num(row[4])
    if total is None:
        raise StatementParseError("portfolio table has no Total row")
    open_value, close_value = _num(total[1]), _num(total[2])
    if abs(open_sum - open_value) > 0.01 or abs(close_sum - close_value) > 0.01:
        raise StatementParseError(f"assets total {close_sum:.2f}, but Total row says {close_value:.2f}")

    rows = []
    for i, line in enumerate(lines[:-1]):
        day, move = _ROW_DATE.match(line), _CASH_MOVE.match(lines[i + 1])
        if day and move:
            amount = abs(_num(move[2])) * (1 if move[1] == "Deposit" else -1)
            rows.append((date.fromisoformat(day[1]), f"Kraken USD {move[1].lower()}", amount, move[3]))

    account = Account(id=ACCOUNT_ID, name="Kraken", institution=INSTITUTION, type=AccountType.CRYPTO)
    return ParseResult(
        data=FinanceData(
            accounts=[account],
            balances=[
                BalanceSnapshot(account_id=ACCOUNT_ID, date=opening, balance=round(open_value, 2)),
                BalanceSnapshot(account_id=ACCOUNT_ID, date=closing, balance=round(close_value, 2)),
            ],
            holdings=[
                Holding(account_id=ACCOUNT_ID, date=closing, symbol=symbol, name=_NAMES.get(symbol, symbol),
                        kind=HoldingKind.CASH if symbol in _CASH else HoldingKind.CRYPTO,
                        quantity=quantity, price=value / quantity, value=value)
                for symbol, (quantity, value) in assets.items()
                if quantity > 0
            ],
            transactions=[
                Transaction(
                    id=transaction_id(ACCOUNT_ID, day, f"{description}|{reference}", round(amount, 2), 0),
                    account_id=ACCOUNT_ID,
                    date=day,
                    description=description,
                    amount=round(amount, 2),
                )
                for day, description, amount, reference in rows
            ],
        )
    )


class KrakenParser:
    name = "kraken"
    patterns = ("kraken-*statement*.pdf",)
    statements_overlap = True

    def parse(self, path: Path) -> ParseResult:
        return parse_text(pdf_text(path))
