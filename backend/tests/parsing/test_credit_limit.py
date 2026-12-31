import pytest

from app.parsing.base import credit_limit


@pytest.mark.parametrize("text, expected", [
    ("Dec 16, 2030 Credit limit $8,000.00", 8000.0),
    ("Credit Access Line $8,000\nBalance over the Credit Access Line $0.00", 8000.0),
    ("Previous Balance $0.00 Total Credit Limit $8,000", 8000.0),
    ("Credit Limit $ 8,000.00 If you make no", 8000.0),
    ("CreditLimit $8,000.00", 8000.0),
    ("Cash Advance Credit Limit $900.00\nAvailable Credit Limit $700", None),
    ("We can apply any unpaid amount against your credit limit.", None),
])
def test_credit_limit(text, expected):
    assert credit_limit(text) == expected
