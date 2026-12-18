"""Made-up but realistic data, so the dashboard can be shown without real finances."""

from datetime import date

from app.models import Account, AccountType, BalanceSnapshot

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
]


class MockDataSource:
    def accounts(self) -> list[Account]:
        return [account for account, _ in _ACCOUNTS]

    def balances(self) -> list[BalanceSnapshot]:
        return [
            BalanceSnapshot(account_id=account.id, date=_AS_OF, balance=balance)
            for account, balance in _ACCOUNTS
        ]
