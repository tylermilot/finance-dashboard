import pytest

from app.parsing.base import StatementParseError
from app.parsing.w2 import parse_text

FORM = """1 Wages,tips,othercomp. 2 Federalincometaxwithheld{extra}
9445.00 900.00
3 Socialsecuritywages 4 Socialsecuritytaxwithheld
9945.00 616.59
5 Medicarewagesandtips 6 Medicaretaxwithheld Note-Fringebenefitsinclude: EmployerPaidLTD$40.00
9945.00 144.20
12b D 500.00 1 SAMPLE STREET
12c AA 600.00
12dDD 3000.00
17Stateincometax 18Localwages,tips,etc.
400.00
"""
TEXT = """2030 W-2 and EARNINGS SUMMARY
GrossPay 10,040.00 10,040.00 10,040.00 10,040.00
SAMPLE CITY PlusGTL(C-Box12) 5.00 5.00 5.00 5.00
Less401(k)(D-Box12) 500.00 N/A N/A 500.00
LessOtherCafe125 100.00 100.00 100.00 100.00
""" + FORM.format(extra=" Reported W-2 Wages 9,445.00 9,945.00 9,945.00 9,445.00") + FORM.format(extra="")


def test_reads_the_year_and_amounts_once():
    result = parse_text(TEXT)
    assert result.warnings == []
    assert result.data.w2s[0].model_dump() == {
        "year": 2030, "gross": 10_000.0,  # less the 40.00 of employer-paid insurance
        "federal": 900.0, "state": 400.0, "social_security": 616.59, "medicare": 144.20,
        "health_insurance": 100.0, "retirement_pre_tax": 500.0, "retirement_roth": 600.0,
    }


def test_warns_when_the_summary_does_not_add_up_and_rejects_other_files():
    assert parse_text(TEXT.replace("LessOtherCafe125 100.00", "LessOtherCafe125 175.00")).warnings
    with pytest.raises(StatementParseError):
        parse_text("Some other PDF")
