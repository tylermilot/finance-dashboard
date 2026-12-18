# personal_finance_dashboard
One place to look at my net worth and spending habits.

Runs locally only. A Python (FastAPI) backend serves the data. A React
frontend (coming in the next PR) shows it in the browser.

## Data privacy
Real statements stay outside this repo. Point the backend at them with the
`FINANCES_DIR` environment variable. `.gitignore` blocks PDFs, CSVs, XLSX
files, databases and `data/`, so parsed data is never committed.

## Backend
```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m uvicorn app.main:app --reload
```
API docs: http://127.0.0.1:8000/docs

Every endpoint takes `?source=mock` (made-up data) or `?source=real`.

Tests:
```powershell
cd backend
.venv\Scripts\python -m pytest
```

## Layout
- `backend/app/models.py`: accounts, balances (shared types)
- `backend/app/sources/`: `mock.py` (fake data), `real.py` (parsed statements)
- `backend/app/services/`: one module per calculation (net worth, ...)
- `backend/app/api/`: one router per dashboard panel
