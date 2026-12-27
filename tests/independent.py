"""Expected KPI values computed a different way: plain Python loops.

SYNTHETIC values come from the simulation truth, less the records the error
injector damaged (it keeps a list of them). REAL values are recomputed from the
UCI workbook rows. Neither uses the cleaning code or SQL.
"""
from __future__ import annotations

import re
import sys
from datetime import date
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from generate_data import make_raw, simulate  # noqa: E402

SOLD = ("Delivered", "Shipped")


@lru_cache(maxsize=None)
def world() -> dict:
    truth = simulate()
    _, errors = make_raw(truth)
    bad_orders = set(errors["bad_order_date"])
    early = set(errors["delivery_before_order"])
    bad_lines = set(errors["missing_quantity"]) | set(errors["negative_quantity"])
    products = {p.product_id: p for p in truth["products"].itertuples()}
    region_of_state = {r.state: r.sales_region for r in truth["regions"].itertuples()}
    region_name = {r.region_id: r.sales_region for r in truth["regions"].itertuples()}
    no_state = set(errors["missing_state"])
    customers = {c.customer_id: "Unknown" if c.customer_id in no_state else region_of_state[c.state]
                 for c in truth["customers"].itertuples()}
    orders = {o.order_id: o for o in truth["orders"].itertuples() if o.order_id not in bad_orders}

    lines = []
    for s in truth["sales"].itertuples():
        order = orders.get(s.order_id)
        if order is None or s.transaction_id in bad_lines:
            continue
        product = products[s.product_id]
        revenue = s.quantity * product.price * (1 - s.discount)
        days = None
        if order.status == "Delivered" and order.order_id not in early:
            days = (order.delivery_date - order.order_date).days
        lines.append({"date": order.order_date, "order": s.order_id, "customer": order.customer_id,
                      "region": customers[order.customer_id], "product": product.product_name,
                      "category": product.category, "status": order.status, "sale": order.status in SOLD,
                      "qty": s.quantity, "revenue": revenue, "cost": s.quantity * product.cost, "days": days})
    marketing = [(m.month, region_name[m.region_id], m.spend, m.conversions) for m in truth["marketing"].itertuples()]
    targets = [(t.month, region_name[t.region_id], t.target_revenue) for t in truth["targets"].itertuples()]
    return {"lines": lines, "marketing": marketing, "targets": targets}


def year(y: int) -> tuple[date, date]:
    return date(y, 1, 1), date(y, 12, 31)


def lines(window, sale: bool = True, **match):
    first, last = window
    return [x for x in world()["lines"]
            if first <= x["date"] <= last and (x["sale"] or not sale) and all(x[k] == v for k, v in match.items())]


def total(window, field: str, **match) -> float:
    return sum(x[field] for x in lines(window, **match))


def orders(window) -> int:
    return len({x["order"] for x in lines(window)})


def buyers(window) -> set:
    return {x["customer"] for x in lines(window)}


def repeat_customers(window) -> int:
    seen: dict = {}
    for x in lines(window):
        seen.setdefault(x["customer"], set()).add(x["order"])
    return sum(len(v) >= 2 for v in seen.values())


def marketing(window, column: int, region: str | None = None) -> float:
    return sum(m[column] for m in world()["marketing"]
               if window[0] <= m[0] <= window[1] and region in (None, m[1]))


def target(window, region: str | None = None) -> float:
    return sum(t[2] for t in world()["targets"] if window[0] <= t[0] <= window[1] and region in (None, t[1]))


def profit_by_product(window) -> dict:
    result: dict = {}
    for x in lines(window):
        result[x["product"]] = result.get(x["product"], 0) + x["revenue"] - x["cost"]
    return result


def monthly_revenue() -> dict:
    result: dict = {}
    for x in world()["lines"]:
        if x["sale"]:
            key = x["date"].strftime("%Y-%m")
            result[key] = result.get(key, 0) + x["revenue"]
    return result


# ------------------------------------------------------------------------ REAL
@lru_cache(maxsize=None)
def real() -> dict:
    """invoice -> [date, customer, revenue] for valid product lines."""
    import pandas as pd

    frame = pd.read_pickle(ROOT / "data" / "raw" / "uci" / "online_retail_II.pkl")
    seen, invoices = set(), {}
    product = re.compile(r"\d{5}")
    for row in frame.itertuples(index=False, name=None):
        row = tuple(None if v != v else v for v in row)
        if row in seen:
            continue
        seen.add(row)
        invoice, code, _, quantity, when, price, customer, _ = row
        if str(invoice).upper().startswith("C") or quantity <= 0 or price <= 0 or not product.match(str(code)):
            continue
        entry = invoices.setdefault(invoice, [when, customer, 0.0])
        entry[0] = min(entry[0], when)
        entry[2] += round(quantity * price, 2)
    return invoices


def real_revenue() -> float:
    return sum(v[2] for v in real().values())


def real_customers() -> int:
    return len({v[1] for v in real().values() if v[1] is not None})


def real_retention(months: int) -> float:
    """Share of customers who bought again exactly N months after their first month."""
    active: dict = {}
    for when, customer, _ in real().values():
        if customer is not None:
            active.setdefault(customer, set()).add(when.year * 12 + when.month)
    last = max(max(v) for v in active.values())
    eligible = [(min(v), v) for v in active.values() if min(v) + months <= last]
    return sum(first + months in v for first, v in eligible) / len(eligible)
