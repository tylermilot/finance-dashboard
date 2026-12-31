# personal_finance_dashboard
One place to look at my net worth and spending habits.

Runs locally only. A Python (FastAPI) backend serves the data. A React
(Vite + TypeScript) frontend shows it in the browser. A switch at the top
flips every panel between made-up mock data and real data. A second
switch picks light or dark mode; until you use it, the dashboard follows your
system.

## Data privacy
Real statements stay outside this repo. Point the backend at them with the
`FINANCES_DIR` environment variable. `.gitignore` blocks PDFs, CSVs, XLSX
files, databases and `data/`, so parsed data is never committed.

Nothing leaves your computer unless you turn on live data (below). Then your bank data reaches this app through Plaid.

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

## Load your real data
Parse every supported statement into `data/finances.json` (gitignored):
```powershell
cd backend
.venv\Scripts\python -m app.ingest --finances-dir "C:\path\to\Finances"
```
Re-run it after adding new statements. Then flip the dashboard switch to **Real data**.

Each parser reads `<Finances>/<parser name>/` (e.g. `chase/`, `citi/`, any subfolders) unless `folders` below points it elsewhere. Parser names: `navy_federal`, `marcus`, `chase`, `capital_one`, `wells_fargo`, `bilt`, `citi`, `cfna`, `navy_federal_card`, `fidelity`, `kraken`, `venmo`, `dayforce`.

Supported so far: Navy Federal checking and savings, Marcus savings, Chase credit cards, Capital One credit cards, Wells Fargo credit cards, Bilt (Cardless) cards, Citi credit cards, CFNA cards, Navy Federal card transaction exports (no balance), Fidelity investment reports (account values, deposits and contributions), Kraken account statements, Venmo monthly statements (CSV), Dayforce payroll earning statement reports (paystubs), ADP W-2s.

### Categories
Ingest gives every transaction a category from the tree in `backend/app/categorize/taxonomy.py`
(e.g. `Take Home > Food > Groceries`) and saves it with the data. Your own merchant rules and
one-off choices go in `data/categories.json` (gitignored; format in `backend/app/categorize/settings.py`).
After editing it, re-apply without re-parsing and see what still needs a category:
```powershell
.venv\Scripts\python -m app.categorize --top 50
```

### Income without paystubs
For months with no paystub, type your yearly salary into `data/income.json` (gitignored; format in
`backend/app/income_estimates.py`). Each salary becomes estimated paychecks split into taxes, retirement
and the rest like your real paystubs. If your paycheck deposits are in a statement, name them with
`deposits` and their amounts are used as take-home pay. Rebuild with `python -m app.categorize`.

A W-2 is better than a salary: put ADP W-2 PDFs (with the earnings summary) in the `w2` folder (or point
`folders` at it). A year with a W-2 and no paystubs then adds up to it exactly; the salary's dates and
`deposits` only decide how it splits between paydays.

Bonuses without a paystub go in `bonuses` in the same file, before tax and as deposited.

### Investments
Money you move from a bank account into an investment account is sorted by where it landed, by matching it to
the deposit on the investment account's own statement: `Retirement investments` for an IRA, `Stock investments`
for a brokerage account, `Crypto investments` for a crypto account. Give your broker's transfers a rule with the
category `Take Home > Investments` to cover the time before that statement is out.

The Investments panel compares what you put into each account with what it is worth. Click an
account to see its own graph. An account with only a balance or two (such as one typed into `manual`) shows
them as dots, since the path between them is unknown. The graph for all accounts adds them up at each month's end,
estimating the days between two balances. Before an account's first balance it uses the money put in.

### Holdings
The Holdings panel lists what an investment account holds as of its newest statement: shares, value, cost and gain.
Pick the account with the buttons, and click a holding to see its own graph. The Fidelity and Kraken parsers read
holdings; for an account typed into `manual`, add them there (format in `backend/app/account_settings.py`). When a
statement gives no costs, the account is compared with the money put in.

### FIRE
The FIRE panel estimates when your investments could cover your spending. It starts from what you spent and invested
over the last 12 full months; type over any number to try another. What you type is kept in your browser only. The math
is in `frontend/src/lib/fire.ts` (`npm test` in `frontend/` checks it).

### Subscriptions
List your subscriptions in `data/subscriptions.json` (gitignored; format in `backend/app/subscriptions.py`): a name,
the text to look for in the statement, and `"every": "year"` for yearly ones. The panel works out the price, the next
charge and what has ended. Charges that repeat monthly and aren't on the list show up as possible subscriptions.
Split one with a friend? Set `share` to your part. Edits show after a page refresh.

### Credit
The Credit panel shows the last purchase on every credit card and warns you when a card has gone almost a year without
one. It also goes through the five things that make up a credit score, using the balances, limits and fees on your
statements. No service gives individuals their score automatically, so type it in with **Add a score**, along with what
only a credit report says and when each card was opened. It is saved in `data/credit.json` (gitignored; format in
`backend/app/credit_file.py`), which is also where to list cards you closed or only use as an authorized user.

### Loans
List your loans in `data/loans.json` (gitignored; format in `backend/app/loans.py`) with what you owed on each date you
looked it up. The newest balance counts as debt in net worth, and the text in `match` finds the payments on your
statements. Edits show after a page refresh.

Loans with a `rate` and a `payment` get a payment planner: type what you can pay a month, pick an order (highest
interest or smallest loan first), and it splits the money over your loans. The math is in `frontend/src/lib/loanPlan.ts`.

### Live data
The Live accounts panel connects banks, cards and brokers through [Plaid](https://plaid.com), so the days since your
newest statements are filled in. It only reads; it can't move money.

1. Sign up at https://dashboard.plaid.com and copy the client ID and Sandbox secret from the Keys page.
2. Put them in `data/plaid.json` (gitignored). Never share the secret or commit it:
   ```json
   { "client_id": "", "secret": "", "environment": "sandbox" }
   ```
3. Refresh the dashboard, pick **Connect an account**, and sign in to a made-up bank with `user_good` / `pass_good`.
   Made-up banks never count in the other panels.
4. For real banks, get Plaid's free Trial plan, then change `environment` to `production` and use the Production secret.

You sign in on a page Plaid hosts, so this app never sees your bank password. The Trial plan allows 10 logins in total;
disconnecting one does not give it back, but signing in again to the same bank uses none.

Statements win: for each account, live data only adds the days after its newest statement. Accounts are matched to your
statements by bank and last four digits; anything unclear asks you first and doesn't count until you choose. The
dashboard refreshes live data when you open it, if the last refresh is over 6 hours old. Access tokens and what was
fetched are kept in `data/live.json` (gitignored). Back it up: losing it means using up new logins.

### Workplace retirement plan
Export your plan's transaction history from Fidelity NetBenefits as CSV (`transactionHistory-*.csv`) into the
`netbenefits` folder (or point `folders` at it). Your contributions and your employer's are read from it:
the employer match shows on the Sankey flowing into Retirement, and estimated paychecks use your real
contributions.

### Local account settings
Anything specific to your accounts goes in `data/accounts.json` (gitignored), never in code.
If a card is replaced or converted and gets a new number, tell ingest it is the same account (`merge`). To change the name the dashboard shows for an account, use `names`. To read a parser's statements from your own folders, use `folders` (paths relative to the Finances folder):
```json
{
  "merge": { "bank-cc-1111": "bank-cc-2222" },
  "names": { "bank-cc-2222": "My Travel Card" },
  "folders": { "chase": ["Cards/Chase"] },
  "manual": [
    { "id": "manual-401k", "name": "401(k)", "institution": "Sample Brokerage", "type": "retirement",
      "balances": [{ "date": "2030-01-31", "balance": 1000.00 }] }
  ]
}
```
For an account with no statement a parser can read (for example a web page saved as an image-only PDF), add it under `manual` and type in its balance on each date you have one.
The old card's balances and transactions move to the new id, so net worth doesn't keep its last balance.

## Frontend
Start the backend first, then:
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. Vite forwards `/api` calls to the backend on port 8000.

## Layout
- `backend/app/models.py`: accounts, balances (shared types)
- `backend/app/sources/`: `mock.py` (fake data), `real.py` (parsed statements)
- `backend/app/parsing/`: one parser per institution, listed in `registry.py`
- `backend/app/live/`: live data through Plaid
- `backend/app/services/`: one module per calculation (net worth, ...)
- `backend/app/api/`: one router per dashboard panel
- `frontend/src/panels/`: one component per dashboard panel, listed in `App.tsx`
- `frontend/src/components/Panel.tsx`: shared panel frame (title, loading, errors)
- `frontend/src/api/useApi.ts`: fetches a path for the selected data source
