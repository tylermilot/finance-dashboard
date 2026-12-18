"""Runtime settings, read from environment variables.

FINANCES_DIR points at the folder of real statements. It lives outside the
repo on purpose so personal data can never be committed.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    finances_dir: Path | None
    cors_origins: list[str]


def load_settings() -> Settings:
    raw_dir = os.environ.get("FINANCES_DIR")
    return Settings(
        finances_dir=Path(raw_dir) if raw_dir else None,
        cors_origins=os.environ.get(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(","),
    )
