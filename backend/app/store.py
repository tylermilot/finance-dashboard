"""Local JSON store for parsed statement data (gitignored)."""

from pathlib import Path

from app.models import FinanceData

FILENAME = "finances.json"


def save(data: FinanceData, data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    path = data_dir / FILENAME
    path.write_text(data.model_dump_json(indent=1), encoding="utf-8")
    return path


def load(data_dir: Path) -> FinanceData:
    path = data_dir / FILENAME
    if not path.exists():
        return FinanceData()
    return FinanceData.model_validate_json(path.read_text(encoding="utf-8"))
