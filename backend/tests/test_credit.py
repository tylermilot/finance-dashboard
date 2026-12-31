"""Credit panel tests. All data is made up; this repo is public."""

from datetime import date

import pytest
from pydantic import ValidationError

from app.credit_file import CreditFile, CreditScore, load
from app.models import Account, AccountType, BalanceSnapshot, FinanceData, Transaction
from app.services.credit import compute_credit
from app.sources.mock import MockDataSource
from app.sources.real import RealDataSource

TODAY = date(2030, 12, 31)


def buy(card: str, day: str, amount: float = 20.0, description: str = "SAMPLE SHOP", category: str | None = None) -> Transaction:
    return Transaction(id=f"{card}{day}{description}", account_id=card, date=date.fromisoformat(day), description=description,
                       amount=-amount, category=category)


def statement(card: str, balance: float, limit: float | None = 1000.0, day: str = "2030-12-20") -> BalanceSnapshot:
    return BalanceSnapshot(account_id=card, date=date.fromisoformat(day), balance=balance, credit_limit=limit)


def compute(transactions=(), balances=(), file: CreditFile | None = None, cards=("a",)):
    data = FinanceData(accounts=[Account(id=c, name=c.upper(), institution="X", type=AccountType.CREDIT_CARD) for c in cards],
                       transactions=list(transactions), balances=list(balances))
    return compute_credit(RealDataSource(data, credit=file or CreditFile(), loans=[]), today=TODAY)


def factor(credit, name: str):
    return next(f for f in credit.factors if f.name == name)


@pytest.mark.parametrize("last, level", [
    ("2030-12-01", "ok"), ("2030-05-01", "ok"), ("2030-04-30", "soon"), ("2030-01-30", "urgent"), ("2029-12-31", "overdue"),
])
def test_alert_as_a_year_without_use_gets_close(last, level):
    [card] = compute([buy("a", last)]).cards
    assert (card.level, card.use_by.year) == (level, int(last[:4]) + 1)
    assert card.days_left == (card.use_by - TODAY).days


def test_an_authorized_users_card_is_listed_last_without_an_alert():
    cards = compute([buy("a", "2029-01-01"), buy("b", "2030-12-01")], cards=("a", "b"), file=CreditFile(authorized_user=["a"])).cards
    assert [(c.id, c.level) for c in cards] == [("b", "ok"), ("a", "not_yours")]
    assert (cards[1].use_by, cards[1].last_used) == (None, date(2029, 1, 1))


def test_payments_and_fees_do_not_count_as_use():
    [card] = compute([
        buy("a", "2030-02-01"),
        buy("a", "2030-06-01", description="ANNUAL FEE", category="Take Home > Fees and interest"),
        buy("a", "2030-07-01", amount=-50.0, description="PAYMENT"),
        buy("a", "2030-08-01", description="BANK ADJUSTMENT", category="Transfer"),
    ]).cards
    assert (card.last_used, card.use_by, card.level) == (date(2030, 2, 1), date(2031, 2, 1), "soon")
    assert card.known_until == date(2030, 8, 1)


def test_leap_day_purchase():
    assert compute([buy("a", "2028-02-29")]).cards[0].use_by == date(2029, 2, 28)


def test_longest_unused_first_and_closed_cards_left_out():
    credit = compute([buy("a", "2030-12-01"), buy("b", "2030-02-01"), buy("c", "2029-01-01")], cards=("a", "b", "c", "d"),
                     file=CreditFile(closed=["c"]))
    assert [(c.id, c.level) for c in credit.cards] == [("d", "unknown"), ("b", "soon"), ("a", "ok")]


@pytest.mark.parametrize("balance, rating, words", [
    (50.0, "good", "best range"), (200.0, "okay", "Pay down $100"), (500.0, "improve", "Pay down $200 to get under 30%, or $400"),
])
def test_amounts_owed(balance, rating, words):
    credit = compute(balances=[statement("a", 1.0, day="2030-11-20"), statement("a", balance)])
    owed = factor(credit, "Amounts owed")
    assert owed.rating == rating and words in owed.action
    assert (credit.used, credit.limit) == (balance, 1000.0)


def test_one_card_near_its_limit_is_named():
    credit = compute(balances=[statement("a", 400.0), statement("b", 0.0, limit=9000.0)], cards=("a", "b"))
    owed = factor(credit, "Amounts owed")
    assert owed.rating == "okay" and "Pay A down" in owed.action


def test_late_fees_in_the_last_two_years():
    assert factor(compute([buy("a", "2030-05-01", description="LATE FEE")]), "Payment history").rating == "improve"
    old = compute([buy("a", "2027-05-01", description="LATE FEE"), buy("a", "2030-05-01", description="PLATE FEE")])
    assert factor(old, "Payment history").rating == "good"


def test_age_is_only_rated_when_the_opening_dates_are_known():
    seen = [buy("a", "2030-06-01")]
    assert factor(compute(seen), "Length of history").rating == "unknown"
    assert factor(compute(seen), "New credit").rating == "unknown"
    known = compute(seen, file=CreditFile(opened={"a": date(2020, 1, 1)}, scores=[CreditScore(date=TODAY, score=700, inquiries=0)]))
    assert factor(known, "Length of history").rating == "good"
    assert factor(known, "New credit").rating == "good"


def test_age_leaves_out_cards_you_only_use():
    credit = compute([buy("a", "2030-06-01"), buy("b", "2010-01-01")], cards=("a", "b"),
                     file=CreditFile(opened={"a": date(2029, 12, 31)}, authorized_user=["b"]))
    assert factor(credit, "Length of history").rating == "improve"


def test_score_band_and_change_since_the_last_one_of_the_same_kind():
    scores = [CreditScore(date=date(2030, m, 1), score=s, model=model)
              for m, s, model in ((1, 700, "FICO 8"), (6, 650, "VantageScore 3.0"), (9, 745, "FICO 8"))]
    score = compute(file=CreditFile(scores=scores)).score
    assert (score.score, score.band, score.change) == (745, "Very good", 45)
    assert compute().score is None


def test_bankcard_scores_have_their_own_scale_and_no_band():
    credit = compute(file=CreditFile(scores=[CreditScore(date=date(2030, 1, 1), score=870, model="FICO Bankcard Score 8")]))
    assert (credit.score.low, credit.score.high, credit.score.band) == (250, 900, None)


def test_history_is_newest_first_and_compares_the_same_kind():
    scores = [CreditScore(date=date(2030, m, 1), score=s, model=model)
              for m, s, model in ((3, 710, "FICO 8"), (1, 700, "FICO 8"), (2, 650, "VantageScore 3.0"))]
    assert [(s.score, s.change) for s in compute(file=CreditFile(scores=scores)).history] == [(710, 10), (650, None), (700, None)]


def test_a_newer_score_keeps_what_the_last_one_said_for_a_year():
    def rated(day):
        scores = [CreditScore(date=date.fromisoformat(day), score=700, inquiries=4, on_time_percent=90), CreditScore(date=TODAY, score=701)]
        credit = compute(file=CreditFile(scores=scores))
        return factor(credit, "New credit").rating, factor(credit, "Payment history").rating
    assert rated("2030-06-01") == ("improve", "improve")
    assert rated("2029-06-01") == ("unknown", "good")


def test_mix_counts_open_loans():
    assert factor(compute_credit(MockDataSource(), today=TODAY), "Credit mix").rating == "good"
    assert factor(compute(), "Credit mix").rating == "okay"


def test_weights_add_up():
    assert sum(f.weight for f in compute().factors) == 100


def test_load(tmp_path):
    assert load(tmp_path) == CreditFile()
    (tmp_path / "credit.json").write_text('{"scores": [{"date": "2030-01-15", "score": 700}]}', encoding="utf-8")
    assert load(tmp_path).scores[0].score == 700
    (tmp_path / "credit.json").write_text('{"scroes": []}', encoding="utf-8")
    with pytest.raises(ValidationError):
        load(tmp_path)
