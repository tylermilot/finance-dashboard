from datetime import date

import pytest

from app.categorize.settings import CategorySettings, Rule
from app.categorize.settings import save as save_rules
from app.live.file import Connection, LiveAccount, LiveFile
from app.live.merge import match_accounts, merge, set_categories
from app.models import (
    Account, AccountType, BalanceSnapshot, ContributionBy, FinanceData, Holding, HoldingKind, RetirementContribution, Transaction,
)

CARD = AccountType.CREDIT_CARD


def txn(id, account, day, amount=-10.0):
    return Transaction(id=id, account_id=account, date=date.fromisoformat(day), description="SAMPLE SHOP", amount=amount)


def statements() -> FinanceData:
    return FinanceData(
        accounts=[Account(id="sample-cc-1111", name="Card", institution="Sample", type=CARD)],
        balances=[BalanceSnapshot(account_id="sample-cc-1111", date=date(2030, 2, 28), balance=100.0)],
        transactions=[txn("s1", "sample-cc-1111", "2030-02-20")],
    )


def live(use_as=None, environment="production", mask="1111", type=CARD, institution="Sample Bank") -> LiveFile:
    return LiveFile(connections=[Connection(
        id="item-1", institution=institution, environment=environment, access_token="x",
        accounts=[LiveAccount(id="acc", name="Live card", institution=institution, type=type, mask=mask, use_as=use_as)],
        transactions=[txn("plaid-old", "acc", "2030-02-20"), txn("plaid-edge", "acc", "2030-02-28"), txn("plaid-new", "acc", "2030-03-01")],
        balances=[BalanceSnapshot(account_id="acc", date=date(2030, 3, 10), balance=250.0)],
    )])


def test_live_data_only_adds_days_after_the_newest_statement():
    merged = merge(statements(), live("sample-cc-1111"))
    assert [t.id for t in merged.transactions] == ["s1", "plaid-new"]
    assert {t.account_id for t in merged.transactions} == {"sample-cc-1111"}
    assert merged.balances[-1].balance == 250.0
    assert len(merged.accounts) == 1


def test_a_newer_statement_replaces_the_live_days_it_covers():
    data = statements()
    data.balances.append(BalanceSnapshot(account_id="sample-cc-1111", date=date(2030, 3, 31), balance=90.0))
    merged = merge(data, live("sample-cc-1111"))
    assert [t.id for t in merged.transactions] == ["s1"] and merged.balances[-1].balance == 90.0


def test_without_a_closing_balance_the_last_purchase_is_not_repeated_when_it_posts_later():
    data = statements()
    data.balances = []
    data.transactions = [txn("s1", "sample-cc-1111", "2030-02-27")]
    found = live("sample-cc-1111")
    found.connections[0].transactions.append(txn("plaid-other", "acc", "2030-03-02", -11.0))
    # plaid-edge is s1 posting a day later; plaid-new has the same amount but is a second purchase.
    assert [t.id for t in merge(data, found).transactions] == ["s1", "plaid-new", "plaid-other"]


@pytest.mark.parametrize("covered, want", [
    ([("2030-02-01", -9.0)], ["s1"]),  # missing from the live days the statement covers: it posted after them
    ([("2030-02-01", -9.0), ("2030-02-27", -33.0)], ["s1", "late"]),  # there already, so the later one is a second purchase
    ([], ["s1", "late"]),  # live data doesn't go back far enough to tell
])
def test_a_purchase_on_the_statement_is_not_repeated_when_it_posts_after_the_closing_day(covered, want):
    data, found = statements(), live("sample-cc-1111")
    data.transactions = [txn("s1", "sample-cc-1111", "2030-02-26", -33.0)]
    found.connections[0].transactions = [txn(f"c{n}", "acc", day, amount) for n, (day, amount) in enumerate(covered)]
    found.connections[0].transactions.append(txn("late", "acc", "2030-03-01", -33.0))
    assert [t.id for t in merge(data, found).transactions] == want


@pytest.mark.parametrize("use_as, environment", [(None, "production"), ("skip", "production"), ("gone-cc-9", "production"),
                                                 ("sample-cc-1111", "sandbox"), ("new", "sandbox")])
def test_unmatched_skipped_and_made_up_accounts_never_count(use_as, environment):
    assert merge(statements(), live(use_as, environment)) == statements()


def test_a_new_account_brings_all_its_days():
    merged = merge(statements(), live("new"))
    assert [a.id for a in merged.accounts] == ["sample-cc-1111", "live-acc"]
    assert sum(t.account_id == "live-acc" for t in merged.transactions) == 3


@pytest.mark.parametrize("extra, want", [
    ({}, "sample-cc-1111"), ({"mask": "2222"}, None), ({"mask": None}, None), ({"mask": "11"}, None),
    ({"institution": "Other Bank"}, None), ({"type": AccountType.CHECKING}, None), ({"use_as": "skip"}, "skip"),
])
def test_matches_only_the_same_bank_kind_and_last_four(extra, want):
    found = live(**extra)
    match_accounts(found.connections[0], statements(), found)
    assert found.connections[0].accounts[0].use_as == want


def test_two_live_accounts_never_share_a_statement_account():
    found = live()
    c = found.connections[0]
    c.accounts.append(c.accounts[0].model_copy(update={"id": "acc2"}))
    match_accounts(c, statements(), found)
    assert [a.use_as for a in c.accounts] == ["sample-cc-1111", None]


def test_live_transactions_follow_your_rules(isolated_data_dir):
    isolated_data_dir.mkdir()
    save_rules(CategorySettings(rules=[Rule(match="SAMPLE SHOP", category="Take Home > Shopping")]), isolated_data_dir)
    found = live("sample-cc-1111")
    merged = set_categories(statements(), found, isolated_data_dir)
    assert {t.category for t in merged.transactions} == {"Take Home > Shopping"}
    assert [t.category for t in found.connections[0].transactions] == [None, None, "Take Home > Shopping"]


def fund(account, day, symbol, name, quantity, kind=HoldingKind.FUND, income=0.0):
    return Holding(account_id=account, date=date.fromisoformat(day), symbol=symbol, name=name, kind=kind, quantity=quantity,
                   price=1.0, value=quantity, yearly_income=income)


def test_live_holdings_keep_the_name_and_kind_the_statement_gave_them():
    data, found = statements(), live("sample-cc-1111")
    data.holdings = [fund("sample-cc-1111", "2030-02-28", "Smpl Idx X", "Sample Index", 10, income=5.0)]
    found.connections[0].holdings = [fund("acc", "2030-03-10", "SMPL.IDX.X", "Vague", 12, HoldingKind.STOCK),
                                     fund("acc", "2030-03-10", "OTHR", "Other", 1)]
    new = [h for h in merge(data, found).holdings if h.date == date(2030, 3, 10)]
    assert [(h.symbol, h.name, h.kind, h.quantity, h.yearly_income) for h in new] == [
        ("Smpl Idx X", "Sample Index", HoldingKind.FUND, 12, 6.0), ("OTHR", "Other", HoldingKind.FUND, 1, 0.0)]


def test_plan_contributions_start_after_the_last_one_on_file():
    def paid(id, account, day):
        return RetirementContribution(id=id, account_id=account, date=date.fromisoformat(day), by=ContributionBy.YOU, source="s", amount=5.0)

    data, found = statements(), live("sample-cc-1111")
    data.retirement_contributions = [paid("c1", "sample-cc-1111", "2030-02-10")]
    found.connections[0].contributions = [paid("p1", "acc", "2030-02-10"), paid("p2", "acc", "2030-02-25")]
    assert [c.id for c in merge(data, found).retirement_contributions] == ["c1", "p2"]
