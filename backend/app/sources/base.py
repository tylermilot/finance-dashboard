from typing import Protocol

from app.models import Account, BalanceSnapshot, Paycheck, Transaction


class DataSource(Protocol):
    """Anything that can supply dashboard data.

    Add a method here when a new panel needs a new kind of data, then
    implement it in both the mock and real sources.
    """

    def accounts(self) -> list[Account]: ...

    def balances(self) -> list[BalanceSnapshot]: ...

    def transactions(self) -> list[Transaction]: ...

    def paychecks(self) -> list[Paycheck]: ...
