"""Cleaning, analytics and edge cases on tiny datasets that can be checked by eye."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

import analytics
import cleaning


def table(header: str, *rows: str) -> pd.DataFrame:
    return pd.DataFrame([r.split(",") for r in rows], columns=header.split(","), dtype=str)


def tiny_raw() -> dict:
    return {
        "regions": table("region_id,country,state,sales_region", "1,United States,Ohio,Midwest"),
        "products": table("product_id,product_name,category,cost,price", "P1,Desk,office supplies ,5,10",
                          "P1,Desk,office supplies ,5,10"),
        "customers": table("customer_id,state,segment", "C1,Ohio,  CONSUMER", "C2,,Corporate"),
        "orders": table("order_id,customer_id,order_date,delivery_date,status",
                        "O1,C1,2026-01-10,2026-01-12,Delivered",
                        "O2,C2,05/02/2026,2025-01-01,Delivered",     # dd/mm; delivery before order
                        "O3,C1,2025-02-30,,Shipped"),                # impossible date
        "sales": table("transaction_id,order_id,product_id,quantity,discount",
                       "T1,O1,P1,2,0", "T1,O1,P1,2,0",               # duplicate
                       "T2,O1,P1,,0", "T3,O1,P1,-1,0",               # missing, negative
                       "T4,O2,P1,3,0.1", "T5,O3,P1,1,0"),            # T5 belongs to a dropped order
        "marketing": table("campaign_id,month,region_id,channel,spend,conversions", "M1,2026-01-01,1,Email,100,0"),
        "targets": table("month,region_id,target_revenue", "2026-01-01,1,50"),
    }


def test_synthetic_cleaning_on_hand_made_rows():
    quality = cleaning.Quality()
    clean = cleaning.clean_synthetic(tiny_raw(), quality)
    assert list(clean["sales"].transaction_id) == ["T1", "T4"]
    assert list(clean["orders"].order_id) == ["O1", "O2"]
    assert pd.isna(clean["orders"].set_index("order_id").delivery_date["O2"])
    assert clean["orders"].set_index("order_id").order_date["O2"] == pd.Timestamp("2026-02-05")
    assert list(clean["products"].category) == ["Office Supplies"]
    assert list(clean["customers"].segment) == ["Consumer", "Corporate"]
    assert list(clean["customers"].region_id) == [1, 0]
    counts = quality.frame().set_index(["table", "rule"]).rows
    assert counts[("sales", "duplicate rows")] == 1
    assert counts[("sales", "missing or non-positive quantity")] == 2
    assert counts[("sales", "line without a usable order")] == 1
    assert counts[("orders", "unreadable order date")] == 1


def test_missing_column_gives_a_readable_error():
    raw = tiny_raw()
    raw["sales"] = raw["sales"].drop(columns="quantity")
    with pytest.raises(ValueError, match="sales: missing column.*quantity"):
        cleaning.clean_synthetic(raw, cleaning.Quality())


def test_dates():
    values = pd.Series(["2026-03-04", "04/03/2026", "2026-02-30", "13/13/2026", "", None, "soon"])
    parsed = cleaning.parse_dates(values)
    assert list(parsed[:2]) == [pd.Timestamp("2026-03-04")] * 2
    assert parsed[2:].isna().all()


def uci_rows() -> pd.DataFrame:
    columns = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]
    day = pd.Timestamp
    return pd.DataFrame([
        ["1", "85000", "a", 2, day("2010-01-05"), 5.0, 100, "UK"],
        ["1", "85000", "a", 2, day("2010-01-05"), 5.0, 100, "UK"],     # duplicate
        ["C2", "85000", "a", -1, day("2010-01-06"), 5.0, 100, "UK"],   # cancellation
        ["3", "85000", "a", 1, day("2010-01-07"), 0.0, 100, "UK"],     # free
        ["4", "POST", "postage", 1, day("2010-01-07"), 3.0, 100, "UK"],
        ["5", "85000", "a", 1, day("2010-01-08"), 4.0, np.nan, "UK"],  # no customer
        ["6", "85000", "a", 1, day("2010-02-08"), 6.0, 100, "UK"],     # returns next month
        ["7", "85000", "a", 1, day("2010-02-09"), 6.0, 200, "UK"],
    ], columns=columns)


def test_uci_cleaning_and_outputs():
    quality = cleaning.Quality()
    lines = cleaning.clean_uci(uci_rows(), quality)
    assert list(lines.Invoice) == ["1", "5", "6", "7"]
    out = cleaning.uci_outputs(lines)
    assert out["uci_invoices"].revenue.sum() == 26.0
    assert len(out["uci_rfm"]) == 2                       # the unknown customer is left out
    cohort = out["uci_cohort"].set_index(["cohort_month", "months_since"])
    assert cohort.retention[("2010-01", 1)] == 1.0
    assert cohort.cohort_size[("2010-02", 0)] == 1


def test_cohort_months_with_nobody_returning_are_zero_not_missing():
    rows = uci_rows()
    rows = rows[rows.Invoice != "6"]
    cohort = cleaning.uci_outputs(cleaning.clean_uci(rows, cleaning.Quality()))["uci_cohort"]
    assert cohort.set_index(["cohort_month", "months_since"]).retention[("2010-01", 1)] == 0


def test_mape_skips_zero_actuals_and_handles_empty():
    assert analytics.mape([100, 0, 200], [110, 5, 180]) == pytest.approx(0.1)
    assert math.isnan(analytics.mape([], []))
    assert math.isnan(analytics.mape([0], [1]))


def test_forecast_needs_enough_history():
    short = pd.Series(range(1, 11), index=pd.date_range("2025-01-01", periods=10, freq="MS"))
    with pytest.raises(ValueError):
        analytics.seasonal_naive(short, 3)
    with pytest.raises(ValueError):
        analytics.holt_winters(short, 3)


def test_seasonal_naive_repeats_last_year():
    series = pd.Series(range(1, 15), index=pd.date_range("2025-01-01", periods=14, freq="MS"))
    assert list(analytics.seasonal_naive(series, 3)) == [3, 4, 5]


def test_customer_features():
    lines = pd.DataFrame({"customer_id": ["A", "A", "B"], "order_id": ["1", "1", "2"], "revenue": [5.0, 7.0, 3.0],
                          "order_date": pd.to_datetime(["2026-01-01", "2026-01-01", "2026-01-09"])})
    result = analytics.customer_features(lines, pd.Timestamp("2026-01-11")).set_index("customer_id")
    assert result.loc["A"].tolist() == [1, 12.0, 10]
    assert result.loc["B"].tolist() == [1, 3.0, 2]
