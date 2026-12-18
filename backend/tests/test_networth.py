from datetime import date

from fastapi.testclient import TestClient

from app.main import app
from app.models import Account, AccountType, BalanceSnapshot
from app.services.networth import compute_net_worth

client = TestClient(app)


class FakeSource:
    def accounts(self):
        return [
            Account(id="chk", name="Checking", institution="Bank", type=AccountType.CHECKING),
            Account(id="cc", name="Card", institution="Bank", type=AccountType.CREDIT_CARD),
        ]

    def balances(self):
        return [
            BalanceSnapshot(account_id="chk", date=date(2026, 1, 1), balance=100.0),
            BalanceSnapshot(account_id="chk", date=date(2026, 2, 1), balance=500.0),
            BalanceSnapshot(account_id="cc", date=date(2026, 2, 1), balance=150.0),
        ]


def test_uses_latest_balance_and_subtracts_liabilities():
    result = compute_net_worth(FakeSource())
    assert result.total_assets == 500.0
    assert result.total_liabilities == 150.0
    assert result.net_worth == 350.0
    assert result.as_of == date(2026, 2, 1)


def test_mock_endpoint_returns_groups():
    body = client.get("/api/net-worth", params={"source": "mock"}).json()
    assert body["net_worth"] == round(body["total_assets"] - body["total_liabilities"], 2)
    assert {g["type"] for g in body["groups"]} >= {"checking", "credit_card"}


def test_real_endpoint_is_empty_until_parsers_exist():
    body = client.get("/api/net-worth", params={"source": "real"}).json()
    assert body["net_worth"] == 0
    assert body["groups"] == []


def test_rejects_unknown_source():
    assert client.get("/api/net-worth", params={"source": "nope"}).status_code == 422
