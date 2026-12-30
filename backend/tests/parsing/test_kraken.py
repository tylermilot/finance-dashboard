"""Kraken parser tests. All statement text is made up; this repo is public."""

from datetime import date

import pytest

from app.models import AccountType, HoldingKind
from app.parsing.base import StatementParseError
from app.parsing.kraken import parse_text

STATEMENT = """Account Statement: Jan 02, 2030 - Mar 31, 2030
All portfolio balances are recorded as of 2030-03-31 12:00:00 UTC
JANE SAMPLE
Portfolio
Asset Wallet Open Qty Open Price (USD) Open Value (USD) Close Qty Close Price (USD) Close Value (USD) Net Change (USD)
BTC Spot 0 - 0 0.001 50,000.00 50.0000 +50.0000
ETH Earn 0.1 1,000.00 100.0000 0.1 1,500.00 150.0000 +50.0000
Total 100.0000 200.0000 +100.0000
Stock Portfolio
Activity
Date (UTC) Type Asset Wallet Amount Price (USD) Fee (USD) Value (USD) Reference
2030-01-03 Spot
Deposit USD 100.0000 1 0 100.0000 REF000
21:29:44 Main
2030-01-03 Instant Spot
USD -49.5000 1 0.5000 -49.5000 REF001
21:31:26 Spend Main
2030-02-10 Earn Spot
ETH 0.0001 1,000.00 0 0.1000 REF002
10:11:15 Reward Main
2030-03-01 Spot
Withdrawal USD -25.0000 1 0 -25.0000 REF003
09:00:00 Main
"""


def test_reads_opening_and_closing_portfolio_value():
    data = parse_text(STATEMENT).data
    [account] = data.accounts
    assert (account.id, account.type) == ("kraken-crypto", AccountType.CRYPTO)
    assert [(b.date, b.balance) for b in data.balances] == [(date(2030, 1, 2), 100.0), (date(2030, 3, 31), 200.0)]


def test_adds_an_asset_up_over_its_wallets():
    text = STATEMENT.replace("Total 100.0000 200.0000", "ETH Spot 0 - 0 0.1 500.00 50.0000 +50.0000\nUSDC Spot 0 - 0 5 1.00 5.0000 +5.0000\nTotal 100.0000 255.0000")
    holdings = parse_text(text).data.holdings
    assert [(h.symbol, h.name, h.kind, h.quantity, h.value, h.cost) for h in holdings] == [
        ("BTC", "Bitcoin", HoldingKind.CRYPTO, 0.001, 50.0, None),
        ("ETH", "Ethereum", HoldingKind.CRYPTO, 0.2, 200.0, None),
        ("USDC", "USD Coin", HoldingKind.CASH, 5.0, 5.0, None),
    ]
    assert holdings[1].price == 1000.0 and holdings[0].date == date(2030, 3, 31)


def test_only_usd_deposits_and_withdrawals_are_transactions():
    deposit, withdrawal = parse_text(STATEMENT).data.transactions
    assert (deposit.date, deposit.description, deposit.amount) == (date(2030, 1, 3), "Kraken USD deposit", 100.0)
    assert (withdrawal.date, withdrawal.amount) == (date(2030, 3, 1), -25.0)


def test_a_deposit_has_the_same_id_in_statements_that_overlap():
    head, rows = STATEMENT.split("2030-01-03 Spot\nDeposit")
    later = head + "2030-02-10" + rows.split("2030-02-10", 1)[1]
    _, withdrawal = parse_text(STATEMENT).data.transactions
    [same] = parse_text(later).data.transactions
    assert same.id == withdrawal.id


def test_rejects_assets_that_do_not_add_up():
    broken = STATEMENT.replace("Total 100.0000 200.0000", "Total 100.0000 999.0000")
    with pytest.raises(StatementParseError, match="Total row"):
        parse_text(broken)


def test_rejects_non_kraken_text():
    with pytest.raises(StatementParseError):
        parse_text("Statement of Account\nSample Checking - 123456789")
