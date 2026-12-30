from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app import store
from app.ingest import ingest
from app.main import app
from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Paycheck, Transaction
from app.parsing.base import ParseResult


class FakeParser:
    """Treats each .txt file as one statement: 'YYYY-MM-DD,name,balance'."""

    name = "fake"
    patterns = ("*.txt",)

    def parse(self, path: Path) -> ParseResult:
        day, name, balance = path.read_text().split(",")
        account = Account(id="fake-1", name=name, institution="Fake", type=AccountType.CHECKING)
        snap = BalanceSnapshot(account_id="fake-1", date=date.fromisoformat(day), balance=float(balance))
        return ParseResult(FinanceData(accounts=[account], balances=[snap]))


def test_ingest_keeps_newest_account_name(tmp_path):
    bank = tmp_path / "fake" / "2026"
    bank.mkdir(parents=True)
    (bank / "b.txt").write_text("2026-02-01,New Name,20")
    (bank / "a.txt").write_text("2026-01-01,Old Name,10")

    data, reports = ingest(tmp_path, parsers=[FakeParser()])

    assert [a.name for a in data.accounts] == ["New Name"]
    assert [b.balance for b in data.balances] == [10.0, 20.0]
    assert reports[0].files == 2 and reports[0].failures == []


def test_real_source_serves_stored_data(isolated_data_dir):
    account = Account(id="x", name="Checking", institution="Bank", type=AccountType.CHECKING)
    snap = BalanceSnapshot(account_id="x", date=date(2026, 1, 1), balance=42.0)
    store.save(FinanceData(accounts=[account], balances=[snap]), isolated_data_dir)

    body = TestClient(app).get("/api/net-worth", params={"source": "real"}).json()
    assert body["net_worth"] == 42.0


def test_ingest_skips_the_same_statement_saved_twice(tmp_path):
    bank = tmp_path / "Bank"
    bank.mkdir()
    (bank / "march.txt").write_text("2026-03-01,Checking,10")
    (bank / "march (copy).txt").write_text("2026-03-01,Checking,10")

    data, reports = ingest(tmp_path, parsers=[FakeParser()], folders={"fake": ["Bank"]})

    assert len(data.balances) == 1
    assert len(reports[0].warnings) == 1
    assert "skipped, same statement as" in reports[0].warnings[0]


def test_ingest_reads_every_configured_folder_and_only_those(tmp_path):
    for folder, day in (("Old Bank", "2026-01-01"), ("New Bank", "2026-02-01"), ("fake", "2026-03-01")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "s.txt").write_text(f"{day},Checking,10")

    data, reports = ingest(tmp_path, parsers=[FakeParser()], folders={"fake": ["Old Bank", "New Bank"]})

    assert [b.date.month for b in data.balances] == [1, 2]
    assert reports[0].files == 2


class FakePayrollParser:
    """Each .txt file lists paychecks as 'YYYY-MM-DD:net' separated by spaces."""

    name = "payroll"
    patterns = ("*.txt",)

    def parse(self, path: Path) -> ParseResult:
        paychecks = []
        for entry in path.read_text().split():
            day, net = entry.split(":")
            paychecks.append(
                Paycheck(id=entry, pay_date=date.fromisoformat(day), period_start=date.fromisoformat(day),
                         period_end=date.fromisoformat(day), gross=float(net), net=float(net))
            )
        return ParseResult(FinanceData(paychecks=paychecks))


def test_ingest_keeps_each_paycheck_once_across_overlapping_reports(tmp_path):
    folder = tmp_path / "payroll"
    folder.mkdir()
    (folder / "2029-2030.txt").write_text("2029-12-15:100 2030-01-15:100")
    (folder / "2030.txt").write_text("2030-01-15:100 2030-02-15:100")

    data, _ = ingest(tmp_path, parsers=[FakePayrollParser()])

    assert [p.pay_date.isoformat() for p in data.paychecks] == ["2029-12-15", "2030-01-15", "2030-02-15"]


class FakeOverlapParser:
    """Each .txt file: 'first-day last-day' then a transaction id per word."""

    name = "overlap"
    patterns = ("*.txt",)
    statements_overlap = True

    def parse(self, path: Path) -> ParseResult:
        first, last, *ids = path.read_text().split()
        return ParseResult(FinanceData(
            balances=[BalanceSnapshot(account_id="a", date=date.fromisoformat(d), balance=1) for d in (first, last)],
            transactions=[Transaction(id=i, account_id="a", date=date.fromisoformat(first), description="x", amount=1) for i in ids],
        ))


def test_ingest_counts_overlapping_statements_once(tmp_path):
    folder = tmp_path / "overlap"
    folder.mkdir()
    (folder / "1 january.txt").write_text("2030-01-01 2030-01-31 one two")
    (folder / "2 year.txt").write_text("2030-01-01 2030-12-31 one two three")  # same first day as January
    (folder / "3 february.txt").write_text("2030-02-01 2030-02-28 three")

    data, reports = ingest(tmp_path, parsers=[FakeOverlapParser()])

    assert sorted(t.id for t in data.transactions) == ["one", "three", "two"]
    assert [b.date.isoformat() for b in data.balances] == ["2030-01-01", "2030-01-31", "2030-02-01", "2030-02-28", "2030-12-31"]
    assert reports[0].warnings == []
