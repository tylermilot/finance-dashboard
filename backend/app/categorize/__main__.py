"""Re-categorize the stored data after editing data/categories.json (no re-parsing).

Also rebuilds estimated paychecks after editing data/income.json.

    python -m app.categorize            # apply rules, save, show what is left
    python -m app.categorize --top 50   # show more groups
"""

import argparse
from collections import Counter

from app import income_estimates, store
from app.categorize import categorize, load
from app.categorize.review import needs_review
from app.config import load_settings
from app.live import file as live_file
from app.live import merge as live_merge
from app.models import PayItemKind


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--top", type=int, default=25, help="how many uncategorized merchant groups to list")
    ap.add_argument("--hints", action="store_true", help="also list transactions categorized only by a bank hint")
    args = ap.parse_args()

    settings = load_settings()
    data = categorize(store.load(settings.data_dir), load(settings.data_dir))
    data = income_estimates.apply(data, income_estimates.load(settings.data_dir))
    store.save(data, settings.data_dir)
    live = live_file.load(settings.data_dir)
    if live.connections:
        data = live_merge.set_categories(data, live, settings.data_dir)
        live_file.save(live, settings.data_dir)

    sources = Counter(t.category_source or "none" for t in data.transactions)
    done = len(data.transactions) - sources["none"]
    print(f"{done}/{len(data.transactions)} transactions categorized: {dict(sources)}")
    # Taxable benefits are never paid out, so they need no category.
    uncategorized_items = sum(
        1 for p in data.paychecks for i in p.items if i.category is None and i.kind is not PayItemKind.TAXABLE_BENEFIT
    )
    print(f"paystub lines without a category: {uncategorized_items}")
    from_w2 = sum(p.from_w2 for p in data.paychecks)
    estimated = sum(p.estimated for p in data.paychecks) - from_w2
    print(f"paychecks: {len(data.paychecks) - estimated - from_w2} from paystubs, {from_w2} from W-2s, "
          f"{estimated} estimated from data/income.json")
    groups = needs_review(data, include_hints=args.hints)
    print(f"{len(groups)} merchant groups need a category. Largest:")
    for g in groups[: args.top]:
        accounts = ",".join(sorted({t.account_id for t in g.transactions}))
        print(f"  {len(g.transactions):4d}  {g.total:>10.2f}  {g.key:<32}  e.g. {g.transactions[0].description[:50]}  [{accounts}]")


if __name__ == "__main__":
    main()
