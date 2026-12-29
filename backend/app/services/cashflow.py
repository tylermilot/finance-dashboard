"""Where the money went: pay -> taxes, retirement, health insurance, take home -> spending.

A node-and-link graph for a Sankey chart, in columns left to right:
  0  Income (gross pay from paystubs, and estimates from data/income.json);
     above it, Other income (checks, interest, card rewards) and, when spending
     beat all of that, From savings, which makes up the difference; and Employer
     match below it (employer 401(k) money)
  1  Take Home, Taxes, Medicare, Social Security, Health Insurance, other
     deductions, then Retirement (your contributions plus the employer's) last,
     next to the Employer match it receives
  2  Spending categories, Unspent, and the income taxes (Federal, State)
  3  Spending subcategories (and the categories folded into Other)
"""

from collections import defaultdict

from pydantic import BaseModel

from app.categorize import taxonomy
from app.models import Paycheck, PayItemKind

TAKE_HOME = "Take Home"
OTHER = "Other"
RETIREMENT = "Retirement"
_DEDUCTION_ORDER = ["Taxes", "Medicare", "Social Security", "Health Insurance"]
_TAX_ORDER = ["Federal", "State"]
# Payroll taxes shown as their own bands rather than under Taxes.
_OWN_BAND = {"Taxes > Social Security": "Social Security", "Taxes > Medicare": "Medicare"}


class FlowNode(BaseModel):
    id: str
    name: str
    column: int
    amount: float
    # What colors the node: a spending category's name, "Other", or one of
    # income, other_income, savings, deduction, take_home, unspent.
    color: str
    # Full path for the tooltip, e.g. "Taxes > Federal".
    label: str


class FlowLink(BaseModel):
    source: str
    target: str
    amount: float


class Flow(BaseModel):
    nodes: list[FlowNode] = []
    links: list[FlowLink] = []


def formatted(amount: float) -> str:
    return f"${amount:,.0f}"


class _Builder:
    def __init__(self) -> None:
        self.flow = Flow()

    def node(self, id: str, name: str, column: int, amount: float, color: str, label: str | None = None) -> str:
        self.flow.nodes.append(FlowNode(id=id, name=name, column=column, amount=round(amount, 2), color=color, label=label or name))
        return id

    def link(self, source: str, target: str, amount: float) -> None:
        if amount > 0.005:
            self.flow.links.append(FlowLink(source=source, target=target, amount=round(amount, 2)))


def _deductions(paychecks: list[Paycheck]) -> tuple[dict[str, dict[str, float]], float, dict[str, float]]:
    """(top-level deduction -> sub -> amount, uncategorized deductions, take-home categories paid from payroll)."""
    tree: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    other = 0.0
    payroll_spend: dict[str, float] = defaultdict(float)
    for p in paychecks:
        for i in p.items:
            if i.kind in (PayItemKind.EARNING, PayItemKind.TAXABLE_BENEFIT) or not i.amount:
                continue
            if not i.category:
                other += i.amount
                continue
            parts = _OWN_BAND.get(i.category, i.category).split(taxonomy.SEP)
            if parts[0] == TAKE_HOME and len(parts) > 1:
                payroll_spend[parts[1]] += i.amount  # e.g. a stock plan paid straight to savings
            else:
                tree[parts[0]][parts[1] if len(parts) > 1 else ""] += i.amount
    return tree, other, payroll_spend


def build_flow(categories, paychecks: list[Paycheck], color_order: list[str], employer_match: float = 0.0,
               other_income: dict[str, float] | None = None) -> Flow:
    """categories: this period's CategorySpend list, largest first.
    other_income: income besides pay, by kind, e.g. {"Interest": 12.5}.
    employer_match: what the employer paid into retirement plans in the period."""
    b = _Builder()
    net = sum(p.net for p in paychecks)
    deductions, other_deductions, payroll_spend = _deductions(paychecks)
    gross = net + other_deductions + sum(sum(subs.values()) for subs in deductions.values()) + sum(payroll_spend.values())

    spend = {c.name: c.amount for c in categories}
    for name, amount in payroll_spend.items():
        spend[name] = spend.get(name, 0.0) + amount
    subs = {c.name: c.subcategories for c in categories}
    spent = sum(spend.values())
    take_home_in = net + sum(payroll_spend.values())
    extras = sorted(((n, a) for n, a in (other_income or {}).items() if a > 0.005), key=lambda na: -na[1])
    other = sum(a for _, a in extras)
    from_savings = max(spent - take_home_in - other, 0.0)
    unspent = max(take_home_in + other - spent, 0.0)

    # Column 0. Savings and other income sit on top: they only feed Take Home, the
    # top of column 1, so their ribbons never cross the ones from Income.
    if from_savings > 0.005:
        b.node("savings", "From savings", 0, from_savings, "savings",
               "From savings: spending beyond the income in this period")
    if other > 0.005:
        b.node("other_income", "Other income", 0, other, "other_income",
               "Other income: " + ", ".join(f"{n.lower()} {formatted(a)}" for n, a in extras))
    if gross > 0.005:
        estimated = sum(p.gross for p in paychecks if p.estimated and not p.from_w2)
        label = "Income (gross pay)"
        if estimated > 0.005:
            label = f"Income (gross pay; {formatted(estimated)} estimated from salary)"
        b.node("income", "Income", 0, gross, "income", label)
    if employer_match > 0.005:
        b.node("employer_match", "Employer match", 0, employer_match, "income",
               "Employer match: what your employer paid into your 401(k)")

    # Column 1: Take Home, then what came out of the paycheck before it
    parts = [f"{formatted(a)} {name}" for name, a in (("net pay", take_home_in), ("other income", other), ("from savings", from_savings)) if a > 0.005]
    take_home_label = f"{TAKE_HOME}: {' + '.join(parts)}"
    b.node(TAKE_HOME, TAKE_HOME, 1, take_home_in + other + from_savings, "take_home", take_home_label)
    b.link("savings", TAKE_HOME, from_savings)
    b.link("other_income", TAKE_HOME, other)
    b.link("income", TAKE_HOME, take_home_in)
    tops = sorted((t for t in deductions if t != RETIREMENT),
                  key=lambda t: (_DEDUCTION_ORDER.index(t) if t in _DEDUCTION_ORDER else 99, t))
    for top in tops:
        total = sum(deductions[top].values())
        b.node(top, top, 1, total, "deduction")
        b.link("income", top, total)
    if other_deductions > 0.005:
        b.node("other_deductions", "Other deductions", 1, other_deductions, "deduction")
        b.link("income", "other_deductions", other_deductions)
    yours = sum(deductions.get(RETIREMENT, {}).values())
    if yours + employer_match > 0.005:
        label = RETIREMENT
        if employer_match > 0.005:
            label = f"Retirement: {formatted(yours)} from your pay + {formatted(employer_match)} employer match"
        b.node(RETIREMENT, RETIREMENT, 1, yours + employer_match, "deduction", label)
        b.link("income", RETIREMENT, yours)
        b.link("employer_match", RETIREMENT, employer_match)

    # Column 2: spending categories, then what each deduction splits into
    ranked = sorted(((n, a) for n, a in spend.items() if a > 0.005), key=lambda na: -na[1])
    own = [(n, a) for n, a in ranked if n in color_order]
    folded = [(n, a) for n, a in ranked if n not in color_order]
    for name, amount in own:
        nid = b.node(f"th:{name}", name, 2, amount, name)
        b.link(TAKE_HOME, nid, amount)
    if folded:
        total = sum(a for _, a in folded)
        b.node("th:Other", OTHER, 2, total, OTHER, f"{OTHER} ({len(folded)} categories)")
        b.link(TAKE_HOME, "th:Other", total)
    if unspent > 0.005:
        b.node("unspent", "Unspent", 2, unspent, "unspent", "Income not spent")
        b.link(TAKE_HOME, "unspent", unspent)
    for top in tops:
        parts = deductions[top]
        if set(parts) == {""}:
            continue  # no subcategories (e.g. Retirement)
        for sub in sorted(parts, key=lambda s: (_TAX_ORDER.index(s) if s in _TAX_ORDER else 99, s)):
            name = sub or "Unspecified"
            nid = b.node(f"{top} > {name}", name, 2, parts[sub], "deduction", f"{top} > {name}")
            b.link(top, nid, parts[sub])

    # Column 3: subcategories, and the categories folded into Other
    for name, _ in own:
        for s in subs.get(name, []):
            nid = b.node(f"th:{name} > {s.name}", s.name, 3, s.amount, name, f"{name} > {s.name}")
            b.link(f"th:{name}", nid, s.amount)
    for name, amount in folded:
        nid = b.node(f"th:Other > {name}", name, 3, amount, OTHER, name)
        b.link("th:Other", nid, amount)
    return b.flow
