from collections import defaultdict
from datetime import date

from app.models import Paycheck, PayItem, PayItemKind
from app.services.cashflow import build_flow
from app.services.spending import Amount, CategorySpend


def paycheck(net: float) -> Paycheck:
    items = [
        PayItem(kind=PayItemKind.EARNING, label="Regular", amount=net + 477.0, category="Income"),
        PayItem(kind=PayItemKind.TAX, label="Fed", amount=200.0, category="Taxes > Federal"),
        PayItem(kind=PayItemKind.TAX, label="State", amount=100.0, category="Taxes > State"),
        PayItem(kind=PayItemKind.TAX, label="Social Security", amount=62.0, category="Taxes > Social Security"),
        PayItem(kind=PayItemKind.TAX, label="Medicare", amount=15.0, category="Taxes > Medicare"),
        PayItem(kind=PayItemKind.PRE_TAX, label="401K", amount=60.0, category="Retirement"),
        PayItem(kind=PayItemKind.POST_TAX, label="Stock plan", amount=30.0, category="Take Home > Savings"),
        PayItem(kind=PayItemKind.POST_TAX, label="Mystery", amount=10.0),
        PayItem(kind=PayItemKind.TAXABLE_BENEFIT, label="Life", amount=5.0),
    ]
    d = date(2030, 1, 15)
    return Paycheck(id=str(net), pay_date=d, period_start=d, period_end=d, gross=net + 477.0, net=net, items=items)


CATS = [
    CategorySpend(name="Food", amount=500.0, subcategories=[Amount(name="Groceries", amount=300.0), Amount(name="Eating out", amount=200.0)]),
    CategorySpend(name="Golfish", amount=50.0),
    CategorySpend(name="Savings", amount=20.0),
]


def balanced(flow) -> None:
    ins, outs = defaultdict(float), defaultdict(float)
    for link in flow.links:
        outs[link.source] += link.amount
        ins[link.target] += link.amount
    for n in flow.nodes:
        if n.id in ins:
            assert abs(ins[n.id] - n.amount) < 0.02, n
        if n.id in outs:
            assert abs(outs[n.id] - n.amount) < 0.02, n


def test_pay_splits_into_taxes_and_take_home_with_unspent_left_over():
    flow = build_flow(CATS, [paycheck(1000.0)], color_order=["Food", "Savings"])
    balanced(flow)
    nodes = {n.id: n for n in flow.nodes}
    assert nodes["income"].amount == 1477.0
    assert nodes["Taxes"].amount == 300.0 and nodes["Taxes > Federal"].column == 2
    assert nodes["Social Security"].amount == 62.0 and nodes["Medicare"].column == 1
    assert [n.name for n in flow.nodes if n.column == 1] == [
        "Take Home", "Taxes", "Medicare", "Social Security", "Other deductions", "Retirement",
    ]
    assert nodes["Retirement"].amount == 60.0 and nodes["other_deductions"].amount == 10.0
    assert nodes["Take Home"].amount == 1030.0          # net pay plus the stock plan paid from payroll
    assert nodes["th:Savings"].amount == 50.0           # 20 from the bank plus 30 from payroll
    assert nodes["th:Other > Golfish"].column == 3
    assert nodes["unspent"].amount == 1030.0 - 600.0
    assert "savings" not in nodes and "other_income" not in nodes


def test_spending_beyond_take_home_comes_from_savings():
    flow = build_flow(CATS, [], color_order=["Food"])
    balanced(flow)
    nodes = {n.id: n for n in flow.nodes}
    assert "income" not in nodes and "unspent" not in nodes
    assert nodes["savings"].amount == 570.0 == nodes["Take Home"].amount


def test_employer_match_flows_into_retirement_alongside_your_contributions():
    flow = build_flow(CATS, [paycheck(1000.0)], color_order=["Food"], employer_match=500.0)
    balanced(flow)
    nodes = {n.id: n for n in flow.nodes}
    assert nodes["employer_match"].column == 0 and nodes["employer_match"].amount == 500.0
    assert nodes["Retirement"].amount == 560.0  # 60 from pay + 500 match
    assert nodes["income"].amount == 1477.0      # the match is not counted as pay
    assert [n.id for n in flow.nodes if n.column == 0][-1] == "employer_match"


def test_other_income_comes_before_savings():
    flow = build_flow(CATS, [], color_order=["Food"], other_income={"Interest": 70.0, "Checks": 100.0})
    balanced(flow)
    nodes = {n.id: n for n in flow.nodes}
    assert nodes["other_income"].amount == 170.0 and nodes["savings"].amount == 400.0
    assert nodes["other_income"].label == "Other income: checks $100, interest $70"
    assert nodes["Take Home"].label == "Take Home: $170 other income + $400 from savings"


def test_other_income_shows_even_when_pay_covers_spending():
    flow = build_flow(CATS, [paycheck(1000.0)], color_order=["Food"], other_income={"Interest": 70.0})
    balanced(flow)
    nodes = {n.id: n for n in flow.nodes}
    assert "savings" not in nodes and nodes["other_income"].amount == 70.0
    assert nodes["unspent"].amount == 1030.0 + 70.0 - 600.0
