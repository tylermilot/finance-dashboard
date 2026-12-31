from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app import store
from app.api.live import plaid_client
from app.live import file
from app.main import app
from app.models import Account, AccountType, FinanceData
from tests.live.fake_plaid import FakePlaid

HEADERS = {"X-Dashboard": "1"}


@pytest.fixture
def plaid(isolated_data_dir):
    fake = FakePlaid()
    isolated_data_dir.mkdir()
    (isolated_data_dir / "plaid.json").write_text('{"client_id": "a", "secret": "b", "environment": "production"}')
    app.dependency_overrides[plaid_client] = fake.client
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def api():
    return TestClient(app, headers=HEADERS)


def connect(api, plaid) -> dict:
    link = api.post("/api/live/link", json={}).json()
    plaid.finish_login()
    assert api.post(f"/api/live/link/{link['id']}/finish").json() == {"state": "done"}
    return api.get("/api/live").json()


def test_says_when_there_are_no_keys(api):
    assert api.get("/api/live").json()["environment"] is None
    assert api.post("/api/live/sync").status_code == 409


def test_connecting_a_bank(api, plaid, isolated_data_dir):
    link = api.post("/api/live/link", json={}).json()
    asked = plaid.calls[-1][1]
    assert asked["products"] == ["transactions"] and asked["transactions"] == {"days_requested": 730}
    assert asked["additional_consented_products"] == ["investments"]
    finish = f"/api/live/link/{link['id']}/finish"
    assert api.post(finish).json() == {"state": "waiting"}
    assert api.get("/api/live").json()["pending"] == [link["id"]]
    plaid.finish_login()
    assert api.post(finish).json() == {"state": "done"}
    assert api.post(finish).json() == {"state": "done"}  # a second tab does not connect it twice
    status = api.get("/api/live").json()
    assert (status["logins_used"], status["pending"], len(status["connections"])) == (1, [], 1)
    assert status["connections"][0]["accounts"][0]["use_as"] is None


def test_tokens_never_leave_the_backend(api, plaid):
    connect(api, plaid)
    for r in (api.get("/api/live"), api.post("/api/live/sync")):
        assert "access-secret" not in r.text and "link-1" not in r.text


def test_token_is_kept_when_the_first_sync_fails(api, plaid, isolated_data_dir):
    plaid.errors["/accounts/get"] = ["INTERNAL_SERVER_ERROR"]
    status = connect(api, plaid)
    assert status["connections"][0]["error"]
    assert file.load(isolated_data_dir).connections[0].access_token == "access-secret-1"


def test_a_failed_exchange_can_be_tried_again(api, plaid):
    link = api.post("/api/live/link", json={}).json()
    plaid.finish_login()
    plaid.errors["/item/public_token/exchange"] = ["INTERNAL_SERVER_ERROR"]
    finish = f"/api/live/link/{link['id']}/finish"
    assert api.post(finish).status_code == 502
    assert api.post(finish).json() == {"state": "done"}


def test_closing_the_sign_in_page_connects_nothing(api, plaid):
    link = api.post("/api/live/link", json={}).json()
    plaid.sessions = [{"finished_at": "2030-03-10T00:00:00Z", "exit": {"error": None}}]
    assert api.post(f"/api/live/link/{link['id']}/finish").json() == {"state": "cancelled"}
    assert api.get("/api/live").json()["pending"] == []


def test_stops_waiting_for_a_page_that_was_never_finished(api, plaid, isolated_data_dir):
    link = api.post("/api/live/link", json={}).json()
    live = file.load(isolated_data_dir)
    live.pending[0].created -= timedelta(hours=2)
    file.save(live, isolated_data_dir)
    assert api.post(f"/api/live/link/{link['id']}/finish").json() == {"state": "cancelled"}


def test_signing_in_again_uses_no_login(api, plaid):
    item = connect(api, plaid)["connections"][0]["id"]
    plaid.errors["/accounts/get"] = ["ITEM_LOGIN_REQUIRED"]
    assert api.post("/api/live/sync").json()["connections"][0]["needs_login"]
    plaid.sessions = []
    link = api.post("/api/live/link", json={"connection_id": item}).json()
    assert "products" not in plaid.calls[-1][1]
    plaid.sessions = [{"finished_at": "2030-03-10T00:00:00Z"}]
    assert api.post(f"/api/live/link/{link['id']}/finish").json() == {"state": "done"}
    status = api.get("/api/live").json()
    assert status["logins_used"] == 1 and not status["connections"][0]["needs_login"]


def test_investments_turned_down_at_first_can_be_allowed_without_a_new_login(api, plaid, isolated_data_dir):
    plaid.accounts = plaid.invested
    plaid.errors["/investments/holdings/get"] = ["ADDITIONAL_CONSENT_REQUIRED"]
    status = connect(api, plaid)
    [item] = status["connections"]
    assert item["accounts"] == [] and item["lists_investments"]
    plaid.sessions = []
    link = api.post("/api/live/link", json={"connection_id": item["id"], "allow_investments": True}).json()
    asked = plaid.calls[-1][1]
    assert asked["additional_consented_products"] == ["investments"] and "products" not in asked and asked["access_token"]
    plaid.finish_login()  # Plaid lists the same login as a result again
    assert api.post(f"/api/live/link/{link['id']}/finish").json() == {"state": "done"}
    status = api.get("/api/live").json()
    [item] = status["connections"]
    assert (status["logins_used"], item["lists_investments"]) == (1, False)
    assert [a["id"] for a in item["accounts"]] == ["acc-ira"]
    assert len(file.load(isolated_data_dir).connections[0].holdings) == 2


def test_the_same_login_twice_stays_one_connection_with_its_choices(api, plaid):
    connect(api, plaid)
    api.post("/api/live/connections/item-1/accounts/acc-card", json={"use_as": "new"})
    [item] = connect(api, plaid)["connections"]
    assert [a["use_as"] for a in item["accounts"]] == ["new"]


def test_closing_the_permission_page_leaves_the_connection_as_it_was(api, plaid, isolated_data_dir):
    plaid.accounts = plaid.accounts + plaid.invested
    plaid.errors["/investments/holdings/get"] = ["ADDITIONAL_CONSENT_REQUIRED"]
    item = connect(api, plaid)["connections"][0]["id"]
    plaid.sessions = []
    link = api.post("/api/live/link", json={"connection_id": item, "allow_investments": True}).json()
    plaid.sessions = [{"finished_at": "2030-03-10T00:00:00Z", "exit": {"error": None}}]
    assert api.post(f"/api/live/link/{link['id']}/finish").json() == {"state": "cancelled"}
    assert not file.load(isolated_data_dir).connections[0].investments_allowed


def test_stops_at_the_login_limit(api, plaid, isolated_data_dir):
    file.save(file.LiveFile(logins_used=10), isolated_data_dir)
    assert api.post("/api/live/link", json={}).status_code == 409
    assert plaid.calls == []


def test_choosing_an_account_makes_it_count(api, plaid, isolated_data_dir):
    store.save(FinanceData(accounts=[
        Account(id="sample-cc-9999", name="Card", institution="Sample", type=AccountType.CREDIT_CARD),
        Account(id="sample-savings-1", name="Savings", institution="Sample", type=AccountType.SAVINGS),
    ]), isolated_data_dir)
    status = connect(api, plaid)
    assert status["connections"][0]["accounts"][0]["could_be"] == ["sample-cc-9999"]
    worth = lambda: api.get("/api/net-worth", params={"source": "real"}).json()["net_worth"]  # noqa: E731
    assert worth() == 0
    url = "/api/live/connections/item-1/accounts/acc-card"
    assert api.post(url, json={"use_as": "sample-savings-1"}).status_code == 422
    assert api.post(url, json={"use_as": "sample-cc-9999"}).status_code == 200
    assert worth() == -250.0


def test_disconnecting_deletes_the_data_but_not_the_count(api, plaid, isolated_data_dir):
    connect(api, plaid)
    status = api.delete("/api/live/connections/item-1").json()
    assert (status["connections"], status["logins_used"]) == ([], 1)
    assert plaid.calls[-1][0] == "/item/remove"


def test_other_websites_cannot_change_anything(plaid):
    outside = TestClient(app)
    assert outside.post("/api/live/sync").status_code == 403
    assert outside.delete("/api/live/connections/item-1").status_code == 403
    asked = outside.options("/api/live/sync", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST",
                                                       "Access-Control-Request-Headers": "x-dashboard"})
    assert "access-control-allow-origin" not in asked.headers
    assert outside.get("/api/live", headers={"Host": "evil.example"}).status_code == 400
