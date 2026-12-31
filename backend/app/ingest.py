"""Parse every statement under FINANCES_DIR and save the result to the local store.

    python -m app.ingest --finances-dir "C:/path/to/Finances"
"""

import argparse
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from app import account_settings, categorize, income_estimates, store
from app.config import load_settings
from app.live import file as live_file
from app.live import merge as live_merge
from app.models import Account, FinanceData
from app.parsing.base import StatementParser, StatementParseError
from app.parsing.registry import PARSERS


@dataclass
class ParserReport:
    parser: str
    files: int = 0
    failures: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _statement_files(parser: StatementParser, finances_dir: Path, folders: list[str]) -> list[Path]:
    files = {
        p
        for folder in folders
        for pattern in parser.patterns
        for p in (finances_dir / folder).rglob(pattern, case_sensitive=False)
    }
    return sorted(files)


def ingest(
    finances_dir: Path,
    parsers: list[StatementParser] = PARSERS,
    folders: dict[str, list[str]] | None = None,
) -> tuple[FinanceData, list[ParserReport]]:
    """folders: parser name -> folders under finances_dir; default is a folder named after the parser."""
    folders = folders or {}
    accounts: dict[str, tuple[date | None, Account]] = {}
    # A statement is identified by (account, closing date). The same statement saved
    # twice under different names would otherwise double-count its transactions.
    statements: dict[tuple[str, date], Path] = {}
    merged = FinanceData()
    paycheck_ids: set[str] = set()
    contribution_ids: set[str] = set()
    overlap_ids: set[str] = set()
    reports = []

    for parser in parsers:
        report = ParserReport(parser.name)
        reports.append(report)
        for path in _statement_files(parser, finances_dir, folders.get(parser.name, [parser.name])):
            report.files += 1
            rel = path.relative_to(finances_dir)
            try:
                result = parser.parse(path)
            except (StatementParseError, ValueError) as exc:
                report.failures.append(f"{rel}: {exc}")
                continue
            keys = [(b.account_id, b.date) for b in result.data.balances]
            if getattr(parser, "statements_overlap", False):
                result.data.balances = [b for b in result.data.balances if (b.account_id, b.date) not in statements]
                result.data.holdings = [h for h in result.data.holdings if (h.account_id, h.date) not in statements]
                result.data.transactions = [t for t in result.data.transactions if t.id not in overlap_ids]
                overlap_ids.update(t.id for t in result.data.transactions)
                duplicate_of = None
            else:
                duplicate_of = next((statements[k] for k in keys if k in statements), None)
            if duplicate_of is not None:
                report.warnings.append(f"{rel}: skipped, same statement as {duplicate_of}")
                continue
            statements.update((k, rel) for k in keys)
            report.warnings.extend(f"{rel}: {w}" for w in result.warnings)
            latest = max((b.date for b in result.data.balances), default=None)
            for account in result.data.accounts:
                # Banks rename account products over time; keep the newest name.
                seen = accounts.get(account.id)
                if seen is None or (latest is not None and (seen[0] is None or latest > seen[0])):
                    accounts[account.id] = (latest, account)
            merged.balances.extend(result.data.balances)
            merged.transactions.extend(result.data.transactions)
            # Payroll reports cover date ranges that can overlap; keep each paycheck once.
            merged.paychecks.extend(p for p in result.data.paychecks if p.id not in paycheck_ids)
            paycheck_ids.update(p.id for p in result.data.paychecks)
            # Plan history exports overlap too; keep each contribution once.
            merged.retirement_contributions.extend(
                c for c in result.data.retirement_contributions if c.id not in contribution_ids
            )
            contribution_ids.update(c.id for c in result.data.retirement_contributions)
            merged.holdings.extend(result.data.holdings)
            # The same W-2 saved twice counts once.
            merged.w2s.extend(w for w in result.data.w2s if w not in merged.w2s)

    merged.accounts = [account for _, account in accounts.values()]
    merged.balances.sort(key=lambda b: (b.account_id, b.date))
    merged.transactions.sort(key=lambda t: (t.date, t.account_id))
    merged.paychecks.sort(key=lambda p: p.pay_date)
    merged.retirement_contributions.sort(key=lambda c: c.date)
    merged.holdings.sort(key=lambda h: (h.account_id, h.date))
    merged.w2s.sort(key=lambda w: w.year)
    return merged, reports


def main() -> None:
    settings = load_settings()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--finances-dir", type=Path, default=settings.finances_dir)
    args = ap.parse_args()
    if args.finances_dir is None:
        ap.error("pass --finances-dir or set FINANCES_DIR")

    local = account_settings.load(settings.data_dir)
    data, reports = ingest(args.finances_dir, folders=local.folders)
    data = account_settings.apply(data, local)
    data = categorize.categorize(data, categorize.load(settings.data_dir))
    data = income_estimates.apply(data, income_estimates.load(settings.data_dir))
    path = store.save(data, settings.data_dir)
    live = live_file.load(settings.data_dir)
    if live.connections:  # new statements can change which live transactions count
        live_merge.set_categories(data, live, settings.data_dir)
        live_file.save(live, settings.data_dir)

    for r in reports:
        print(f"{r.parser}: {r.files} files, {len(r.failures)} failed, {len(r.warnings)} warnings")
        for line in r.failures + r.warnings:
            print(f"  - {line}")
    print(f"{len(data.accounts)} accounts, {len(data.transactions)} transactions, {len(data.paychecks)} paychecks, "
          f"{len(data.retirement_contributions)} retirement contributions, {len(data.w2s)} W-2s -> {path}")


if __name__ == "__main__":
    main()
