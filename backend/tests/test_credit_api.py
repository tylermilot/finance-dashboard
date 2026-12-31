"""Typing in scores and opening dates. All data is made up; this repo is public."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import credit_file, store
from app.main import app
from app.models import Account, AccountType, FinanceData, Transaction

SCORE = {"date": "2025-01-15", "score": 700, "model": "FICO 8", "source": "Sample Bank", "on_time_percent": 100, "inquiries": 1}


@pytest.fixture
def api(isolated_data_dir):
    store.save(FinanceData(accounts=[
        Account(id="sample-cc-1", name="Card", institution="Sample", type=AccountType.CREDIT_CARD),
        Account(id="sample-savings-1", name="Savings", institution="Sample", type=AccountType.SAVINGS),
    ], transactions=[
        Transaction(id="t1", account_id="sample-cc-1", date=date(2021, 3, 4), description="SAMPLE SHOP", amount=-5.0),
    ]), isolated_data_dir)
    credit_file.save(credit_file.CreditFile(authorized_user=["sample-cc-9"]), isolated_data_dir)
    return TestClient(app, headers={"X-Dashboard": "1"})


def test_adding_replacing_and_removing_a_score(api, isolated_data_dir):
    assert api.post("/api/credit/scores", json=SCORE).status_code == 204
    assert api.post("/api/credit/scores", json=SCORE | {"score": 710}).status_code == 204
    assert api.post("/api/credit/scores", json=SCORE | {"model": "VantageScore 3.0"}).status_code == 204
    shown = api.get("/api/credit", params={"source": "real"}).json()
    assert sorted(s["score"] for s in shown["history"]) == [700, 710]
    assert credit_file.load(isolated_data_dir).authorized_user == ["sample-cc-9"]
    assert api.delete("/api/credit/scores/2025-01-15", params={"model": "FICO 8"}).status_code == 204
    assert api.delete("/api/credit/scores/2025-01-15", params={"model": "FICO 8"}).status_code == 404
    assert [s.model for s in credit_file.load(isolated_data_dir).scores] == ["VantageScore 3.0"]


@pytest.mark.parametrize("wrong", [
    {"score": 870}, {"score": 200}, {"score": 240, "model": "FICO Bankcard Score 8"}, {"on_time_percent": 101}, {"inquiries": -1},
    {"date": (date.today() + timedelta(days=2)).isoformat()}, {"date": "0202-01-01"}, {"scroe": 1},
])
def test_impossible_scores_are_refused(api, wrong, isolated_data_dir):
    assert api.post("/api/credit/scores", json=SCORE | wrong).status_code == 422
    assert credit_file.load(isolated_data_dir).scores == []


def test_a_bankcard_score_can_be_over_850(api):
    assert api.post("/api/credit/scores", json=SCORE | {"score": 870, "model": "FICO Bankcard Score 8"}).status_code == 204


def test_opening_dates(api, isolated_data_dir):
    url = "/api/credit/opened"
    assert api.post(url, json={"sample-cc-1": "2020-05-01"}).status_code == 204
    assert api.post(url, json={}).status_code == 204
    [card] = api.get("/api/credit", params={"source": "real"}).json()["cards"]
    assert (card["since"], card["since_known"]) == ("2020-05-01", True)
    assert api.post(url, json={"sample-savings-1": "2020-05-01"}).status_code == 422
    assert api.post(url, json={"sample-cc-1": "0020-05-01"}).status_code == 422
    assert api.post(url, json={"sample-cc-1": None}).status_code == 204
    assert credit_file.load(isolated_data_dir).opened == {}


def test_a_card_cannot_be_opened_after_its_first_purchase(api, isolated_data_dir):
    refused = api.post("/api/credit/opened", json={"sample-cc-1": "2021-03-05"})
    assert refused.status_code == 422 and "Mar 4, 2021" in refused.json()["detail"]
    assert credit_file.load(isolated_data_dir).opened == {}
    assert api.post("/api/credit/opened", json={"sample-cc-1": "2021-03-04"}).status_code == 204


def test_other_websites_cannot_change_anything(api, isolated_data_dir):
    outside = TestClient(app)
    assert outside.post("/api/credit/scores", json=SCORE).status_code == 403
    assert outside.post("/api/credit/opened", json={}).status_code == 403
    assert outside.delete("/api/credit/scores/2025-01-15", params={"model": "FICO 8"}).status_code == 403
