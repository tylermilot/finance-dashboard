"""NetBenefits history tests. Plan, funds and amounts are made up; this repo is public."""

import csv
import io
from datetime import date

import pytest

from app.models import ContributionBy
from app.parsing.base import StatementParseError
from app.parsing.netbenefits import parse_rows

CSV = """Date,Plan name,Plan number,Transaction type,Transaction description,Investment,Source,Contributed by,Shares/units,Amount
02/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employer,SAMPLE INDEX FUND,EMPLOYER MATCH,Employer,10,150.00
02/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employer,SAMPLE BOND FUND,EMPLOYER MATCH,Employer,5,50.00
01/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employee,SAMPLE INDEX FUND,ROTH BASIC,You,1.5,30.00
01/14/2030,SAMPLE PLAN,00000,Contribution,Contributions: Employee,SAMPLE BOND FUND,ROTH BASIC,You,0.5,10.25
01/20/2030,SAMPLE PLAN,00000,Dividend,Dividend,SAMPLE INDEX FUND,ROTH BASIC,You,0.1,2.00
01/21/2030,SAMPLE PLAN,00000,Exchange Out,Exchange Out,SAMPLE INDEX FUND,ROTH BASIC,You,-1,-20.00
"""


def rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def test_fund_rows_add_up_to_one_contribution_per_day_source_and_contributor():
    out = parse_rows(rows(CSV)).data.retirement_contributions
    assert [(c.date, c.by, c.source, c.amount) for c in out] == [
        (date(2030, 1, 14), ContributionBy.YOU, "ROTH BASIC", 40.25),
        (date(2030, 2, 14), ContributionBy.EMPLOYER, "EMPLOYER MATCH", 200.0),
    ]
    assert len({c.id for c in out}) == 2


def test_ids_are_stable_across_runs():
    assert [c.id for c in parse_rows(rows(CSV)).data.retirement_contributions] == [
        c.id for c in parse_rows(rows(CSV)).data.retirement_contributions
    ]


def test_rejects_other_csv_files():
    with pytest.raises(StatementParseError):
        parse_rows(rows("Date,Description,Amount\n01/01/2030,Coffee,-3.00\n"))
