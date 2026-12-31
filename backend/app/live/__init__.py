"""Live balances, transactions and holdings through Plaid (see README, "Live data").

  plaid.py    talks to Plaid's API
  convert.py  turns Plaid's answers into this app's models
  file.py     what is kept in <DATA_DIR>/live.json (gitignored)
  link.py     connecting a bank, and signing in again
  sync.py     fetching what is new
  merge.py    joining live data with your statements
"""
