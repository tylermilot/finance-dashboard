"""Give every transaction and paystub line a category from app.categorize.taxonomy.

Order, first match wins:
  1. manual: a category chosen for one transaction id (assignments)
  2. rule: your own rules, in order (data/categories.json, gitignored)
  3. builtin: generic rules that hold for anyone (e.g. a card's payment received)
  4. hint: the bank's own category label, when the statement has one

After that, bank transfers that match a deposit in an investment account are
sorted by that account's type (matched; see app.categorize.investments).

Merchant rules are personal (they say where you shop), so they only ever live
in data/categories.json. Categories are saved with the data at ingest time.
"""

from app.categorize.engine import categorize
from app.categorize.settings import CategorySettings, Rule, load, save

__all__ = ["CategorySettings", "Rule", "categorize", "load", "save"]
