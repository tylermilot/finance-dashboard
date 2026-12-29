"""ADP W-2 with earnings summary (one PDF per year).

The first copy on page 1, as extracted text (spaces are often missing):

    2030 W-2 and EARNINGS SUMMARY
    GrossPay 10,040.00 10,040.00 10,040.00 10,040.00
    PlusGTL(C-Box12) 5.00 ...
    Less401(k)(D-Box12) 500.00 N/A N/A 500.00
    LessOtherCafe125 100.00 ...
    1 Wages,tips,othercomp. 2 Federalincometaxwithheld
    9445.00 900.00
    Note-Fringebenefitsinclude: EmployerPaidLTD$40.00
    12c AA 600.00
    17Stateincometax 18Localwages,tips,etc.
    400.00

Only the year and amounts are kept: no name, address, employer or ID numbers.
Employer-paid disability insurance (LTD) is taken out of gross pay, because it
is taxed but never paid to you; paystubs leave it out of gross as well.
"""

import re
from pathlib import Path

import pdfplumber

from app.models import W2, FinanceData
from app.parsing.base import ParseResult, StatementParseError, parse_money

_MONEY = r"([\d,]+\.\d\d)"
_YEAR = re.compile(r"\b(20\d\d)\s*W-2\s*and\s*EARNINGS\s*SUMMARY", re.I)
_GROSS = re.compile(rf"Gross\s*Pay\s+{_MONEY}")
_GTL = re.compile(rf"Plus\s*GTL\s*\(C-Box\s*12\)\s*{_MONEY}")
_CAFE = re.compile(rf"Less\s*Other\s*Cafe\s*125\s*{_MONEY}")
_LTD = re.compile(rf"Employer\s*Paid\s*LTD\s*\$?\s*{_MONEY}")
_BOX_12 = re.compile(rf"\b12\s*[a-d]\s*([A-Z]{{1,2}})\s+{_MONEY}")
_STATE_TAX = re.compile(rf"17\s*State\s*income\s*tax[^\n]*\n\s*{_MONEY}")
_PRE_TAX_CODES = {"D", "E", "G", "S"}  # 401(k), 403(b), 457(b), SIMPLE
_ROTH_CODES = {"AA", "BB", "EE"}


def _boxes(text: str, label: str) -> tuple[float, float]:
    """The two amounts on their own line under a label such as '3 Social security wages'."""
    m = re.search(rf"\b{label}[^\n]*\n(?:[^\n]*\n)??\s*{_MONEY}\s+{_MONEY}", text)
    if m is None:
        raise StatementParseError(f"W-2 box not found: {label}")
    return parse_money(m[1]), parse_money(m[2])


def _optional(pattern: re.Pattern, text: str) -> float:
    m = pattern.search(text)
    return parse_money(m[1]) if m else 0.0


def parse_text(text: str) -> ParseResult:
    year, gross = _YEAR.search(text), _GROSS.search(text)
    if year is None or gross is None:
        raise StatementParseError("not an ADP W-2 with an earnings summary")
    wages, federal = _boxes(text, r"1\s*Wages,\s*tips")
    _, social_security = _boxes(text, r"3\s*Social\s*security\s*wages")
    medicare_wages, medicare = _boxes(text, r"5\s*Medicare\s*wages")

    # The page repeats the form for each copy; codes appear once per form.
    codes: dict[str, float] = {}
    for code, amount in _BOX_12.findall(text):
        codes.setdefault(code, parse_money(amount))
    pre_tax = sum(v for c, v in codes.items() if c in _PRE_TAX_CODES)
    roth = sum(v for c, v in codes.items() if c in _ROTH_CODES)
    paid, cafeteria = parse_money(gross[1]), _optional(_CAFE, text)

    taxable = paid + _optional(_GTL, text) - cafeteria
    warnings = []
    if abs(taxable - medicare_wages) > 0.05 or abs(taxable - pre_tax - wages) > 0.05:
        warnings.append("gross pay less deductions does not match boxes 1 and 5")
    w2 = W2(
        year=int(year[1]), gross=round(paid - _optional(_LTD, text), 2), federal=federal,
        state=_optional(_STATE_TAX, text), social_security=social_security, medicare=medicare,
        health_insurance=cafeteria, retirement_pre_tax=round(pre_tax, 2), retirement_roth=round(roth, 2),
    )
    return ParseResult(FinanceData(w2s=[w2]), warnings)


class W2Parser:
    name = "w2"
    patterns = ("*W2*.pdf", "*W-2*.pdf")

    def parse(self, path: Path) -> ParseResult:
        with pdfplumber.open(path) as pdf:
            return parse_text(pdf.pages[0].extract_text() or "")
