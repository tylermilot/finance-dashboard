"""Stands in for Plaid's servers: one made-up bank with a card, and one made-up broker."""

import json
from datetime import date

import httpx

from app.live.plaid import PlaidClient, PlaidKeys

TODAY = date(2030, 3, 10)


def raw_transaction(n: int, day: str, amount: float, name: str = "SAMPLE SHOP", **extra) -> dict:
    return {
        "transaction_id": f"t{n}", "account_id": "acc-card", "date": day, "amount": amount, "name": name,
        "original_description": None, "pending": False, "personal_finance_category": None, **extra,
    }


def raw_account(id: str, kind: str, subtype: str, mask: str, current: float, limit: float | None = None) -> dict:
    return {"account_id": id, "name": f"Sample {subtype}", "official_name": None, "type": kind, "subtype": subtype,
            "mask": mask, "balances": {"current": current, "limit": limit}}


class FakePlaid:
    def __init__(self, environment="production"):
        self.environment = environment
        self.calls: list[tuple[str, dict]] = []
        # path -> errors to give first, in order
        self.errors: dict[str, list[str]] = {}
        self.sessions: list[dict] = []
        self.accounts = [raw_account("acc-card", "credit", "credit card", "1111", 250.0, 5000.0)]
        self.invested = [raw_account("acc-ira", "investment", "roth", "2222", 1100.0)]
        self.pages = [{"added": [raw_transaction(1, "2030-02-20", 40.0), raw_transaction(2, "2030-03-05", 60.0)]}]

    def client(self) -> PlaidClient:
        keys = PlaidKeys(client_id="sample-id", secret="sample-secret", environment=self.environment)
        return PlaidClient(keys, httpx.MockTransport(self._answer))

    def finish_login(self, institution="Sample Bank"):
        self.sessions = [{"finished_at": "2030-03-10T00:00:00Z", "results": {"item_add_results": [
            {"public_token": "public-1", "institution": {"name": institution}}]}}]

    def _answer(self, request: httpx.Request) -> httpx.Response:
        path, body = request.url.path, json.loads(request.content)
        self.calls.append((path, body))
        if self.errors.get(path):
            return httpx.Response(400, json={"error_code": self.errors[path].pop(0), "error_message": "Sample problem"})
        return httpx.Response(200, json=getattr(self, path.strip("/").replace("/", "_"))(body))

    def link_token_create(self, body):
        return {"link_token": "link-1", "hosted_link_url": "https://plaid.example/link-1"}

    def link_token_get(self, body):
        return {"link_sessions": self.sessions}

    def item_public_token_exchange(self, body):
        return {"access_token": "access-secret-1", "item_id": "item-1"}

    def item_remove(self, body):
        return {}

    def accounts_get(self, body):
        return {"accounts": self.accounts}

    def transactions_sync(self, body):
        at = int(body.get("cursor") or 0)
        page = self.pages[at] if at < len(self.pages) else {}
        after = min(at + 1, len(self.pages))
        return {"added": [], "modified": [], "removed": [], "next_cursor": str(after), "has_more": after < len(self.pages),
                "transactions_update_status": "HISTORICAL_UPDATE_COMPLETE", **page}

    def investments_holdings_get(self, body):
        return {
            "accounts": self.invested,
            "securities": [
                {"security_id": "s1", "name": "Sample Index ETF", "ticker_symbol": "SMPL", "type": "etf"},
                {"security_id": "s2", "name": "Sample Cash", "ticker_symbol": None, "type": "cash", "is_cash_equivalent": True},
            ],
            "holdings": [
                {"account_id": "acc-ira", "security_id": "s1", "quantity": 10, "institution_price": 100.0,
                 "institution_value": 1000.0, "cost_basis": 800.0},
                {"account_id": "acc-ira", "security_id": "s2", "quantity": 100, "institution_price": 1.0,
                 "institution_value": 100.0, "cost_basis": 100.0},
            ],
        }

    def investments_transactions_get(self, body):
        rows = [
            {"investment_transaction_id": f"i{n}", "account_id": "acc-ira", "date": "2030-03-02", "amount": amount, "type": type,
             "subtype": subtype, "name": name}
            for n, (amount, type, subtype, name) in enumerate([
                (-200.0, "cash", "contribution", "CONTRIBUTION"), (150.0, "buy", "buy", "SAMPLE ETF"),
                (-3.0, "cash", "dividend", "SAMPLE ETF"), (50.0, "buy", "contribution", "SAMPLE FUND - contribution"),
                (-0.5, "cash", "deposit", "SAMPLE FUND - realizedGainLoss"), (0.2, "cash", "withdrawal", "SAMPLE FUND - realizedGainLoss"),
            ])
        ]
        offset = body["options"]["offset"]
        return {"investment_transactions": rows[offset : offset + 2], "total_investment_transactions": len(rows)}
