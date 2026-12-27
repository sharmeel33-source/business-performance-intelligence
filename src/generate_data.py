"""SYNTHETIC DATA: a fictional North American retailer, January 2023 - November 2026.

A clean "truth" is simulated, then errors are injected into the raw files.
Fixed seed, so every run produces the same data.
"""
from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger("generate_data")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "synthetic"
SEED = 7
MONTHS = pd.date_range("2023-01-01", "2026-11-01", freq="MS")
N_ORDERS = 30000
N_CUSTOMERS = 4000

# sales region: (share of customers, country, states)
REGIONS = {
    "Northeast": (0.24, "United States", ["New York", "Massachusetts", "Pennsylvania"]),
    "Southeast": (0.19, "United States", ["Florida", "Georgia", "North Carolina"]),
    "Midwest": (0.20, "United States", ["Illinois", "Ohio", "Michigan"]),
    "West": (0.25, "United States", ["California", "Washington", "Colorado"]),
    "Canada": (0.12, "Canada", ["Ontario", "Quebec", "British Columbia"]),
}
# category: (price range, margin range, share of lines)
CATEGORIES = {
    "Electronics": ((40, 420), (0.12, 0.28), 0.22), "Home and Kitchen": ((15, 160), (0.30, 0.50), 0.24),
    "Office Supplies": ((4, 60), (0.35, 0.55), 0.22), "Outdoor": ((20, 240), (0.25, 0.42), 0.16),
    "Personal Care": ((6, 45), (0.40, 0.62), 0.16),
}
SEGMENTS = {"Consumer": (0.62, 1.0), "Small Business": (0.27, 1.6), "Corporate": (0.11, 2.6)}  # share, qty factor
SEASON = [0.86, 0.82, 0.93, 0.95, 1.00, 0.97, 0.94, 1.02, 1.01, 1.07, 1.32, 1.46]
CHANNELS = ["Search", "Social", "Email", "Display"]


def simulate(seed: int = SEED) -> dict[str, pd.DataFrame]:
    """Clean truth tables."""
    rng = np.random.default_rng(seed)

    regions = pd.DataFrame([(i, country, state, name) for i, (name, (_, country, states)) in
                            enumerate(REGIONS.items(), 1) for state in states],
                           columns=["region_id", "country", "state", "sales_region"])

    product_rows = []
    cats = list(CATEGORIES)
    for i in range(1, 101):
        category = cats[(i - 1) % len(cats)]
        (low, high), (mlow, mhigh), _ = CATEGORIES[category]
        price = round(float(rng.uniform(low, high)), 2)
        cost = round(price * (1 - float(rng.uniform(mlow, mhigh))), 2)
        product_rows.append((f"P{i:03d}", f"{category.split()[0]} {i:03d}", category, cost, price))
    products = pd.DataFrame(product_rows, columns=["product_id", "product_name", "category", "cost", "price"])

    names = list(REGIONS)
    region_p = np.array([REGIONS[n][0] for n in names])
    seg_names = list(SEGMENTS)
    seg_p = np.array([SEGMENTS[s][0] for s in seg_names])
    customer_rows = []
    for i in range(1, N_CUSTOMERS + 1):
        region = names[rng.choice(len(names), p=region_p)]
        customer_rows.append((f"C{i:05d}", str(rng.choice(REGIONS[region][2])),
                              seg_names[rng.choice(len(seg_names), p=seg_p)]))
    customers = pd.DataFrame(customer_rows, columns=["customer_id", "state", "segment"])

    # Customers join over time, buy at different rates and some stop buying.
    joined = rng.integers(-12, len(MONTHS) - 2, N_CUSTOMERS)
    lifetime = rng.geometric(1 / 26, N_CUSTOMERS)
    rate = rng.gamma(0.8, 1.0, N_CUSTOMERS)

    month_weight = np.array([SEASON[m.month - 1] * (1 + 0.0075 * i) * rng.normal(1, 0.035)
                             for i, m in enumerate(MONTHS)])
    orders_per_month = rng.multinomial(N_ORDERS, month_weight / month_weight.sum())

    popularity = rng.gamma(1.3, 1.0, len(products))
    share = np.array([CATEGORIES[c][2] for c in products.category])
    product_p = popularity * share
    product_p /= product_p.sum()
    segment_of = customers.segment.to_numpy()

    order_rows, sale_rows = [], []
    order_no = line_no = 0
    for index, month in enumerate(MONTHS):
        alive = (joined <= index) & (index < joined + lifetime)
        weight = np.where(alive, rate, 0.0)
        buyers = rng.choice(N_CUSTOMERS, size=orders_per_month[index], p=weight / weight.sum())
        days = month.days_in_month
        for buyer in buyers:
            order_no += 1
            order_day = month + pd.Timedelta(days=int(rng.integers(0, days)))
            status = str(rng.choice(["Delivered", "Shipped", "Returned", "Cancelled"], p=[0.90, 0.03, 0.04, 0.03]))
            wait = max(int(rng.normal(4 if status == "Delivered" else 3, 1.5)), 1)
            delivery = order_day + pd.Timedelta(days=wait) if status in ("Delivered", "Returned") else None
            order_id = f"O{order_no:06d}"
            order_rows.append((order_id, customers.customer_id[buyer], order_day.date(),
                               delivery.date() if delivery is not None else None, status))
            for product in rng.choice(len(products), size=1 + rng.poisson(1.5), p=product_p):
                line_no += 1
                quantity = 1 + rng.poisson(0.9 * SEGMENTS[segment_of[buyer]][1])
                discount = float(rng.choice([0, 0.05, 0.10, 0.20], p=[0.70, 0.14, 0.11, 0.05]))
                sale_rows.append((f"T{line_no:06d}", order_id, products.product_id[product], int(quantity), discount))
    orders = pd.DataFrame(order_rows, columns=["order_id", "customer_id", "order_date", "delivery_date", "status"])
    sales = pd.DataFrame(sale_rows, columns=["transaction_id", "order_id", "product_id", "quantity", "discount"])

    revenue_guess = 0.0
    marketing_rows, target_rows = [], []
    for index, month in enumerate(MONTHS):
        for region_id, name in enumerate(names, 1):
            for channel in CHANNELS:
                spend = float(rng.uniform(600, 1600)) * REGIONS[name][0] * 5 * SEASON[month.month - 1]
                conversions = int(spend / rng.uniform(22, 48))
                marketing_rows.append((month.date(), region_id, channel, round(spend, 2), conversions))
    marketing = pd.DataFrame(marketing_rows, columns=["month", "region_id", "channel", "spend", "conversions"])
    marketing.insert(0, "campaign_id", [f"M{i:05d}" for i in range(1, len(marketing) + 1)])

    # Targets: a planned revenue per region and month (set before the year, so not exact).
    joinedf = sales.merge(orders, on="order_id").merge(products, on="product_id").merge(customers, on="customer_id")
    revenue_guess = (joinedf.quantity * joinedf.price * (1 - joinedf.discount)).sum()
    base = revenue_guess / len(MONTHS) / 1.16 * 0.88
    for index, month in enumerate(MONTHS):
        for region_id, name in enumerate(names, 1):
            ambition = {"Northeast": 1.00, "Southeast": 1.10, "Midwest": 1.06, "West": 0.96, "Canada": 1.12}[name]
            target = base * REGIONS[name][0] * SEASON[month.month - 1] * (1 + 0.0075 * index) * ambition
            target_rows.append((month.date(), region_id, round(float(target), -2)))
    targets = pd.DataFrame(target_rows, columns=["month", "region_id", "target_revenue"])

    return {"regions": regions, "products": products, "customers": customers, "orders": orders,
            "sales": sales, "marketing": marketing, "targets": targets}


def make_raw(truth: dict[str, pd.DataFrame], seed: int = SEED) -> tuple[dict[str, pd.DataFrame], dict]:
    """Inject errors. Returns (raw tables as text, record of what was damaged)."""
    rng = np.random.default_rng(seed + 1)
    raw = {name: frame.astype(object).map(lambda v: "" if v is None or v != v else str(v))
           for name, frame in truth.items()}
    errors: dict = {}

    def pick(frame: pd.DataFrame, n: int, used: set) -> list:
        chosen = rng.choice([i for i in frame.index if i not in used], size=n, replace=False)
        used.update(chosen)
        return list(chosen)

    sales, used = raw["sales"], set()
    for label, value, n in (("missing_quantity", "", 120), ("negative_quantity", "-1", 60)):
        rows = pick(sales, n, used)
        sales.loc[rows, "quantity"] = value
        errors[label] = sorted(sales.loc[rows, "transaction_id"])
    raw["sales"] = pd.concat([sales, sales.loc[pick(sales, 400, used)]], ignore_index=True)

    orders, used = raw["orders"], set()
    rows = pick(orders, 90, used)
    orders.loc[rows, "order_date"] = "2025-02-30"
    errors["bad_order_date"] = sorted(orders.loc[rows, "order_id"])
    rows = pick(orders, 700, used)
    orders.loc[rows, "order_date"] = orders.loc[rows, "order_date"].map(lambda s: f"{s[8:]}/{s[5:7]}/{s[:4]}")
    delivered = [i for i in orders.index if orders.at[i, "delivery_date"] and i not in used]
    rows = list(rng.choice(delivered, size=80, replace=False))
    orders.loc[rows, "delivery_date"] = "2022-01-01"
    errors["delivery_before_order"] = sorted(orders.loc[rows, "order_id"])

    customers, used = raw["customers"], set()
    rows = pick(customers, 45, used)
    customers.loc[rows, "state"] = ""
    errors["missing_state"] = sorted(customers.loc[rows, "customer_id"])
    rows = pick(customers, 120, used)
    customers.loc[rows, "segment"] = "  " + customers.loc[rows, "segment"].str.upper()
    raw["customers"] = pd.concat([customers, customers.loc[pick(customers, 30, used)]], ignore_index=True)

    products = raw["products"]
    rows = pick(products, 12, set())
    products.loc[rows, "category"] = products.loc[rows, "category"].str.lower() + " "
    errors["duplicate_rows"] = {"sales": 400, "customers": 30}
    return raw, errors


def write_raw(raw: dict[str, pd.DataFrame], out: Path = OUT) -> None:
    """Write the raw files: CSV for some tables, Excel for others."""
    out.mkdir(parents=True, exist_ok=True)
    for name in ("regions", "orders", "sales", "marketing"):
        raw[name].to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
    for name in ("products", "customers", "targets"):
        raw[name].to_excel(out / f"{name}.xlsx", index=False, sheet_name=name)


def main() -> None:
    """Command-line entry point."""
    raw, _ = make_raw(simulate())
    write_raw(raw)
    for name, frame in raw.items():
        log.info("raw %-10s %7s rows", name, len(frame))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    main()
