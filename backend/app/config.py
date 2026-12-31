"""Runtime settings, read from environment variables.

FINANCES_DIR points at the folder of real statements. It lives outside the
repo on purpose so personal data can never be committed.

DATA_DIR is where parsed data is stored. It defaults to <repo>/data, which
.gitignore excludes.
"""

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    finances_dir: Path | None
    data_dir: Path
    cors_origins: list[str]
    allowed_hosts: list[str]


def load_settings() -> Settings:
    raw_dir = os.environ.get("FINANCES_DIR")
    return Settings(
        finances_dir=Path(raw_dir) if raw_dir else None,
        data_dir=Path(os.environ.get("DATA_DIR", REPO_ROOT / "data")),
        cors_origins=os.environ.get(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(","),
        allowed_hosts=os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(","),
    )
