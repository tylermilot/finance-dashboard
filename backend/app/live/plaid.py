"""A small client for the parts of Plaid's API the dashboard uses. It only ever reads.

Keys come from <DATA_DIR>/plaid.json (gitignored):

    {"client_id": "...", "secret": "...", "environment": "sandbox"}

environment: "sandbox" for Plaid's made-up banks, "production" for real ones. Each has its own secret.
"""

import json
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr

FILENAME = "plaid.json"

Environment = Literal["sandbox", "production"]


class PlaidKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_id: str = Field(min_length=1)
    secret: SecretStr = Field(min_length=1)
    environment: Environment = "sandbox"


def load_keys(data_dir: Path) -> PlaidKeys | None:
    """None when there is no file, or its keys are still blank."""
    path = data_dir / FILENAME
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if not raw.get("client_id") or not raw.get("secret"):
        return None
    return PlaidKeys.model_validate(raw)


class PlaidError(Exception):
    """What Plaid said went wrong. Never holds keys or tokens."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{message} ({code})")
        self.code = code


class PlaidClient:
    def __init__(self, keys: PlaidKeys, transport: httpx.BaseTransport | None = None):
        self.environment = keys.environment
        self._auth = {"client_id": keys.client_id, "secret": keys.secret.get_secret_value()}
        self._http = httpx.Client(
            base_url=f"https://{keys.environment}.plaid.com", timeout=60, transport=transport,
        )

    def post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = self._http.post(path, json={**self._auth, **body})
        except httpx.HTTPError as exc:
            raise PlaidError("NO_CONNECTION", "Could not reach Plaid") from exc
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.is_success:
            return data
        raise PlaidError(data.get("error_code") or f"HTTP_{response.status_code}",
                         data.get("error_message") or "Plaid could not answer")
