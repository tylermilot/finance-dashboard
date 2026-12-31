"""Real data: what `python -m app.ingest` parsed from your statements, plus live data for the days since."""

from app import credit_file, loans, subscriptions
from app.config import load_settings
from app.credit_file import CreditFile
from app.live import merge
from app.loans import Loan
from app.models import Account, BalanceSnapshot, FinanceData, Holding, Paycheck, RetirementContribution, Transaction
from app.subscriptions import Subscription


class RealDataSource:
    def __init__(
        self,
        data: FinanceData | None = None,
        subscriptions: list[Subscription] | None = None,
        credit: CreditFile | None = None,
        loans: list[Loan] | None = None,
    ):
        self._data = data if data is not None else merge.load(load_settings().data_dir)
        self._subscriptions = subscriptions
        self._credit = credit
        self._loans = loans

    def accounts(self) -> list[Account]:
        known = {a.id for a in self._data.accounts}
        return self._data.accounts + [loan.account for loan in self.loans() if loan.id not in known]

    def balances(self) -> list[BalanceSnapshot]:
        return self._data.balances + [b for loan in self.loans() for b in loan.snapshots]

    def transactions(self) -> list[Transaction]:
        return self._data.transactions

    def paychecks(self) -> list[Paycheck]:
        return self._data.paychecks

    def retirement_contributions(self) -> list[RetirementContribution]:
        return self._data.retirement_contributions

    def holdings(self) -> list[Holding]:
        return self._data.holdings

    def subscriptions(self) -> list[Subscription]:
        if self._subscriptions is not None:
            return self._subscriptions
        return subscriptions.load(load_settings().data_dir)

    def credit(self) -> CreditFile:
        return self._credit if self._credit is not None else credit_file.load(load_settings().data_dir)

    def loans(self) -> list[Loan]:
        return self._loans if self._loans is not None else loans.load(load_settings().data_dir)
