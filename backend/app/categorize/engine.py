from app.categorize import builtin
from app.categorize.investments import match_investments
from app.categorize.settings import CategorySettings
from app.models import FinanceData


def categorize(data: FinanceData, settings: CategorySettings) -> FinanceData:
    """Return data with every transaction's and paystub line's category set (or None)."""
    account_types = {a.id: a.type for a in data.accounts}
    transactions = []
    for t in data.transactions:
        category, source = _pick(t, account_types.get(t.account_id), settings)
        transactions.append(t.model_copy(update={"category": category, "category_source": source}))

    pay_rules = settings.pay_items + builtin.PAY_ITEMS
    paychecks = []
    for p in data.paychecks:
        if p.estimated:  # made up from a salary; its items already carry categories
            paychecks.append(p)
            continue
        items = [
            i.model_copy(update={"category": next((r.category for r in pay_rules if r.pattern.search(i.label)), None)})
            for i in p.items
        ]
        paychecks.append(p.model_copy(update={"items": items}))
    transactions = match_investments(data.model_copy(update={"transactions": transactions}))
    return data.model_copy(update={"transactions": transactions, "paychecks": paychecks})


def _pick(t, account_type, settings: CategorySettings) -> tuple[str | None, str | None]:
    if t.id in settings.assignments:
        return settings.assignments[t.id], "manual"
    for source, rules in (("rule", settings.rules), ("builtin", builtin.RULES)):
        for rule in rules:
            if rule.applies(t.description, t.amount, t.account_id, account_type):
                return rule.category, source
    if t.bank_category in builtin.BANK_HINTS:
        return builtin.BANK_HINTS[t.bank_category], "hint"
    return None, None
