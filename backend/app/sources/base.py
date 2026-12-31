from typing import Protocol

from app.credit_file import CreditFile
from app.loans import Loan
from app.models import Account, BalanceSnapshot, Holding, Paycheck, RetirementContribution, Transaction
from app.subscriptions import Subscription


class DataSource(Protocol):
    """Anything that can supply dashboard data.

    Add a method here when a new panel needs a new kind of data, then
    implement it in both the mock and real sources.
    """

    def accounts(self) -> list[Account]: ...

    def balances(self) -> list[BalanceSnapshot]: ...

    def transactions(self) -> list[Transaction]: ...

    def paychecks(self) -> list[Paycheck]: ...

    def retirement_contributions(self) -> list[RetirementContribution]: ...

    def holdings(self) -> list[Holding]: ...

    def subscriptions(self) -> list[Subscription]: ...

    def credit(self) -> CreditFile: ...

    def loans(self) -> list[Loan]: ...
