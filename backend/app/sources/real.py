"""Real data parsed from the statements in FINANCES_DIR.

Parsers arrive in later PRs. Until then this source is empty, and the API
reports that no real data has been loaded.
"""

from app.models import Account, BalanceSnapshot


class RealDataSource:
    def accounts(self) -> list[Account]:
        return []

    def balances(self) -> list[BalanceSnapshot]:
        return []
