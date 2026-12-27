"""Pandas cleaning and validation for the SYNTHETIC files and the REAL UCI data.

Every rule records how many rows it touched, which feeds the data-quality report.
"""
from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

log = logging.getLogger("cleaning")

ROOT = Path(__file__).resolve().parents[1]
UCI_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
UCI_DIR = ROOT / "data" / "raw" / "uci"


class Quality:
    """Collects (dataset, table, rule, rows affected, action)."""

    def __init__(self) -> None:
        self.rows: list[dict] = []

    def add(self, dataset: str, table: str, rule: str, count: int, action: str) -> None:
        """Record one rule and how many rows it touched."""
        self.rows.append({"dataset": dataset, "table": table, "rule": rule, "rows": int(count), "action": action})

    def frame(self) -> pd.DataFrame:
        """The collected rules as a table."""
        return pd.DataFrame(self.rows)


def parse_dates(values: pd.Series) -> pd.Series:
    """Accept yyyy-mm-dd or dd/mm/yyyy; anything else (or an impossible date) is NaT."""
    text = values.fillna("").astype(str).str.strip()
    iso = pd.to_datetime(text.where(text.str.match(r"^\d{4}-\d{2}-\d{2}$")), format="%Y-%m-%d", errors="coerce")
    dmy = pd.to_datetime(text.where(text.str.match(r"^\d{2}/\d{2}/\d{4}$")), format="%d/%m/%Y", errors="coerce")
    return iso.fillna(dmy)


def require_columns(frame: pd.DataFrame, columns: list[str], name: str) -> None:
    """Fail early with a readable message when a file is not what we expect."""
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise ValueError(f"{name}: missing column(s) {', '.join(missing)}")


def drop_duplicates(frame: pd.DataFrame, key: str, table: str, quality: Quality) -> pd.DataFrame:
    """Remove repeated rows and repeated keys, and record how many."""
    result = frame.drop_duplicates().drop_duplicates(subset=key)
    quality.add("SYNTHETIC", table, "duplicate rows", len(frame) - len(result), "removed")
    return result


def clean_synthetic(raw: dict[str, pd.DataFrame], quality: Quality) -> dict[str, pd.DataFrame]:
    """raw: tables of text. Returns typed, validated tables."""
    require_columns(raw["sales"], ["transaction_id", "order_id", "product_id", "quantity", "discount"], "sales")
    require_columns(raw["orders"], ["order_id", "customer_id", "order_date", "delivery_date", "status"], "orders")

    regions = raw["regions"].copy()
    regions["region_id"] = regions.region_id.astype(int)

    products = drop_duplicates(raw["products"], "product_id", "products", quality).copy()
    fixed = products.category.str.strip().str.lower()
    names = {c.lower(): c for c in ["Electronics", "Home and Kitchen", "Office Supplies", "Outdoor", "Personal Care"]}
    quality.add("SYNTHETIC", "products", "category spelling", (products.category != fixed.map(names)).sum(), "standardised")
    products["category"] = fixed.map(names)
    products[["cost", "price"]] = products[["cost", "price"]].astype(float)

    customers = drop_duplicates(raw["customers"], "customer_id", "customers", quality).copy()
    segment = customers.segment.str.strip().str.title()
    quality.add("SYNTHETIC", "customers", "segment spelling", (customers.segment != segment).sum(), "standardised")
    customers["segment"] = segment
    quality.add("SYNTHETIC", "customers", "missing state", (customers.state == "").sum(), "region set to Unknown")
    customers["state"] = customers.state.replace("", "Unknown")
    customers = customers.merge(regions[["state", "region_id"]], on="state", how="left")
    customers["region_id"] = customers.region_id.fillna(0).astype(int)
    regions = pd.concat([regions, pd.DataFrame([{"region_id": 0, "country": "Unknown", "state": "Unknown",
                                                 "sales_region": "Unknown"}])], ignore_index=True)

    orders = drop_duplicates(raw["orders"], "order_id", "orders", quality).copy()
    orders["order_date"] = parse_dates(orders.order_date)
    quality.add("SYNTHETIC", "orders", "unreadable order date", orders.order_date.isna().sum(), "order and its lines removed")
    orders = orders[orders.order_date.notna()].copy()
    orders["delivery_date"] = parse_dates(orders.delivery_date)
    early = orders.delivery_date < orders.order_date
    quality.add("SYNTHETIC", "orders", "delivery before order", early.sum(), "delivery date blanked")
    orders.loc[early, "delivery_date"] = pd.NaT

    sales = drop_duplicates(raw["sales"], "transaction_id", "sales", quality).copy()
    sales["quantity"] = pd.to_numeric(sales.quantity, errors="coerce")
    sales["discount"] = sales.discount.astype(float)
    invalid = sales.quantity.isna() | (sales.quantity <= 0)
    quality.add("SYNTHETIC", "sales", "missing or non-positive quantity", invalid.sum(), "removed")
    sales = sales[~invalid]
    orphan = ~sales.order_id.isin(orders.order_id)
    quality.add("SYNTHETIC", "sales", "line without a usable order", orphan.sum(), "removed")
    sales = sales[~orphan].copy()
    sales["quantity"] = sales.quantity.astype(int)

    marketing = raw["marketing"].copy()
    marketing["month"] = parse_dates(marketing.month)
    marketing = marketing.astype({"region_id": int, "spend": float, "conversions": int})
    targets = raw["targets"].copy()
    targets["month"] = parse_dates(targets.month)
    targets = targets.astype({"region_id": int, "target_revenue": float})
    return {"regions": regions, "products": products, "customers": customers, "orders": orders,
            "sales": sales, "marketing": marketing, "targets": targets}


# ------------------------------------------------------------------------ REAL
def download_uci(folder: Path = UCI_DIR) -> Path:
    """Download the UCI zip once and return the path of the workbook."""
    workbook = folder / "online_retail_II.xlsx"
    if workbook.exists():
        return workbook
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / "online_retail_II.zip"
    response = requests.get(UCI_URL, timeout=600, headers={"User-Agent": "portfolio-project"})
    response.raise_for_status()
    archive.write_bytes(response.content)
    with zipfile.ZipFile(archive) as z:
        z.extract("online_retail_II.xlsx", folder)
    return workbook


def load_uci(folder: Path = UCI_DIR) -> pd.DataFrame:
    """Read both yearly sheets and append them. Cached as a pickle (ignored by Git)."""
    cache = folder / "online_retail_II.pkl"
    if cache.exists():
        return pd.read_pickle(cache)
    sheets = pd.read_excel(download_uci(folder), sheet_name=None, dtype={"Invoice": str, "StockCode": str})
    frame = pd.concat(sheets.values(), ignore_index=True)
    frame.to_pickle(cache)
    return frame


def clean_uci(frame: pd.DataFrame, quality: Quality) -> pd.DataFrame:
    """Return valid product sales lines. Customer ID may be missing."""
    require_columns(frame, ["Invoice", "StockCode", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"], "UCI")
    q = lambda rule, count, action: quality.add("REAL", "online_retail", rule, count, action)
    q("rows as downloaded", len(frame), "sheets appended")
    result = frame.drop_duplicates()
    q("exact duplicate rows", len(frame) - len(result), "removed")
    cancelled = result.Invoice.astype(str).str.upper().str.startswith("C")
    q("cancellation lines", cancelled.sum(), "removed from sales")
    result = result[~cancelled]
    bad = (result.Quantity <= 0) | (result.Price <= 0)
    q("zero or negative quantity or price", bad.sum(), "removed")
    result = result[~bad]
    service = ~result.StockCode.astype(str).str.match(r"^\d{5}")
    q("non-product codes (postage, fees, manual)", service.sum(), "removed")
    result = result[~service].copy()
    q("missing customer ID", result["Customer ID"].isna().sum(), "kept for sales only")
    result["revenue"] = np.round(result.Quantity * result.Price, 2)
    q("valid sales lines", len(result), "used")
    return result


def uci_outputs(lines: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Invoice table, RFM segments and monthly cohort retention."""
    invoices = (lines.groupby("Invoice", as_index=False)
                .agg(invoice_date=("InvoiceDate", "min"), customer_id=("Customer ID", "first"),
                     country=("Country", "first"), items=("Quantity", "sum"), revenue=("revenue", "sum")))
    invoices["invoice_date"] = invoices.invoice_date.dt.normalize()
    invoices["customer_id"] = invoices.customer_id.astype("Int64")
    invoices["revenue"] = invoices.revenue.round(2)

    known = invoices.dropna(subset=["customer_id"])
    as_of = known.invoice_date.max() + pd.Timedelta(days=1)
    rfm = known.groupby("customer_id", as_index=False).agg(
        last=("invoice_date", "max"), first=("invoice_date", "min"),
        frequency=("Invoice", "count"), monetary=("revenue", "sum"))
    rfm["recency_days"] = (as_of - rfm["last"]).dt.days
    for column, source, ascending in (("r", "recency_days", False), ("f", "frequency", True), ("m", "monetary", True)):
        rank = rfm[source].rank(method="first", ascending=ascending)
        rfm[column] = pd.qcut(rank, 5, labels=[1, 2, 3, 4, 5]).astype(int)
    rfm["segment"] = np.select(
        [(rfm.r >= 4) & (rfm.f >= 4), (rfm.r >= 3) & (rfm.f >= 3), (rfm.r >= 4),
         (rfm.r <= 2) & (rfm.f >= 3)],
        ["Champions", "Loyal", "Recent", "At risk"], default="Hibernating")
    rfm = rfm[["customer_id", "recency_days", "frequency", "monetary", "r", "f", "m", "segment"]]
    rfm["monetary"] = rfm.monetary.round(2)

    month = known.invoice_date.dt.to_period("M")
    first = month.groupby(known.customer_id).transform("min")
    since = (month.dt.year - first.dt.year) * 12 + (month.dt.month - first.dt.month)
    cohort = (pd.DataFrame({"cohort_month": first.astype(str), "months_since": since,
                            "customer_id": known.customer_id})
              .groupby(["cohort_month", "months_since"], as_index=False).customer_id.nunique()
              .rename(columns={"customer_id": "customers"}))
    # Every month that could be observed gets a row, also when nobody came back.
    last = month.max()
    size = cohort[cohort.months_since == 0].set_index("cohort_month").customers
    grid = pd.DataFrame([(c, k) for c in size.index for k in range((last - pd.Period(c, "M")).n + 1)],
                        columns=["cohort_month", "months_since"])
    cohort = grid.merge(cohort, on=["cohort_month", "months_since"], how="left").fillna({"customers": 0})
    cohort["customers"] = cohort.customers.astype(int)
    cohort["cohort_size"] = cohort.cohort_month.map(size)
    cohort["retention"] = (cohort.customers / cohort.cohort_size).round(6)
    return {"uci_invoices": invoices.rename(columns={"Invoice": "invoice"}), "uci_rfm": rfm, "uci_cohort": cohort}
