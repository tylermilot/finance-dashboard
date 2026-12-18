"""Fidelity NetBenefits workplace plan history (transactionHistory-*.csv).

    Date,Plan name,Plan number,Transaction type,Transaction description,Investment,Source,Contributed by,Shares/units,Amount
    01/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employee,SAMPLE INDEX FUND,ROTH BASIC,You,1.5,30.00
    01/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employee,SAMPLE BOND FUND,ROTH BASIC,You,0.5,10.00
    02/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employer,SAMPLE INDEX FUND,EMPLOYER MATCH,Employer,10,200.00

Only Contribution rows are kept: money paid into the plan, by you or your
employer. Each contribution is split across the funds you invest in; the rows
for one date, contributor and source add up to one RetirementContribution.
Dividends, exchanges, fees and market changes stay inside the plan and show up
in its balance. The plan's name and number are not kept.
"""

import csv
import hashlib
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

from app.models import ContributionBy, FinanceData, RetirementContribution
from app.parsing.base import ParseResult, StatementParseError, parse_money

ACCOUNT_ID = "fidelity-401k"
_COLUMNS = {"Date", "Transaction type", "Source", "Contributed by", "Amount"}
_BY = {"you": ContributionBy.YOU, "employer": ContributionBy.EMPLOYER}


def parse_rows(rows: list[dict[str, str]], account_id: str = ACCOUNT_ID) -> ParseResult:
    if not rows or not _COLUMNS <= set(rows[0]):
        raise StatementParseError("missing NetBenefits columns; not a transaction history export?")
    totals: dict[tuple[date, ContributionBy, str], float] = defaultdict(float)
    warnings = []
    for n, row in enumerate(rows, start=2):  # line 1 is the header
        if row["Transaction type"].strip() != "Contribution":
            continue
        by = _BY.get(row["Contributed by"].strip().lower())
        if by is None:
            warnings.append(f"line {n}: unknown contributor {row['Contributed by']!r}, skipped")
            continue
        day = datetime.strptime(row["Date"].strip(), "%m/%d/%Y").date()
        totals[(day, by, row["Source"].strip())] += parse_money(row["Amount"])
    contributions = []
    for (day, by, source), amount in sorted(totals.items()):
        raw = f"{account_id}|{day.isoformat()}|{by}|{source}|{amount:.2f}"
        contributions.append(RetirementContribution(
            id=hashlib.sha1(raw.encode()).hexdigest()[:16], account_id=account_id,
            date=day, by=by, source=source, amount=round(amount, 2),
        ))
    if not contributions:
        warnings.append("no contributions found")
    return ParseResult(FinanceData(retirement_contributions=contributions), warnings)


class NetBenefitsParser:
    name = "netbenefits"
    patterns = ("transactionHistory*.csv",)

    def parse(self, path: Path) -> ParseResult:
        with path.open(encoding="utf-8-sig", newline="") as f:
            return parse_rows(list(csv.DictReader(f)))
