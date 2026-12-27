"""One command: raw files -> cleaning -> SQLite -> analysis -> forecast -> outputs.

Run:  python src/run_pipeline.py
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

import analytics
import cleaning
import generate_data
import reports

log = logging.getLogger("pipeline")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "synthetic"
PROCESSED = ROOT / "data" / "processed"
DB = PROCESSED / "business.db"
REPORTS = ROOT / "reports"
SYNTHETIC_TABLES = ["regions", "products", "customers", "orders", "sales", "marketing", "targets"]


def read_raw(folder: Path = RAW) -> dict[str, pd.DataFrame]:
    """Raw synthetic files as text. Generates them first if they are missing."""
    if not (folder / "sales.csv").exists():
        generate_data.write_raw(generate_data.make_raw(generate_data.simulate())[0], folder)
    tables = {n: pd.read_csv(folder / f"{n}.csv", dtype=str, keep_default_na=False)
              for n in ("regions", "orders", "sales", "marketing")}
    for n in ("products", "customers", "targets"):
        tables[n] = pd.read_excel(folder / f"{n}.xlsx", dtype=str).fillna("")
    return tables


def iso_dates(frame: pd.DataFrame) -> pd.DataFrame:
    """Dates as yyyy-mm-dd text for SQLite and CSV."""
    result = frame.copy()
    for column in result.select_dtypes("datetime").columns:
        result[column] = result[column].dt.strftime("%Y-%m-%d")
    return result


def load_database(clean: dict, real: dict, db: Path = DB) -> sqlite3.Connection:
    """Create the SQLite database and load synthetic and real tables."""
    db.parent.mkdir(parents=True, exist_ok=True)
    db.unlink(missing_ok=True)
    connection = sqlite3.connect(db)
    connection.executescript((ROOT / "sql" / "schema.sql").read_text(encoding="utf-8"))
    for name in SYNTHETIC_TABLES:
        iso_dates(clean[name]).to_sql(name, connection, if_exists="append", index=False)
    for name, frame in real.items():
        iso_dates(frame).to_sql(name.replace("uci_", "real_").replace("invoices", "invoice"), connection, index=False)
    connection.commit()
    return connection


def run_queries(connection: sqlite3.Connection) -> dict[str, pd.DataFrame]:
    """Run every query in sql/analysis_queries.sql, keyed by its name."""
    text = (ROOT / "sql" / "analysis_queries.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)
    return {parts[i]: pd.read_sql_query(parts[i + 1], connection) for i in range(1, len(parts), 2)}


def valid_lines(connection: sqlite3.Connection) -> pd.DataFrame:
    """Sales lines that count as revenue, with real dates."""
    lines = pd.read_sql_query("SELECT * FROM v_sales", connection)
    lines["order_date"] = pd.to_datetime(lines.order_date)
    return lines


def write_processed(clean: dict, real: dict, segments: pd.DataFrame, predicted: pd.DataFrame,
                    out: Path = PROCESSED) -> None:
    """CSV files that Power BI imports. Sales are split by year so Power Query appends them."""
    synthetic, real_dir = out / "synthetic", out / "real"
    synthetic.mkdir(parents=True, exist_ok=True)
    real_dir.mkdir(parents=True, exist_ok=True)

    def save(frame: pd.DataFrame, path: Path) -> None:
        iso_dates(frame).to_csv(path, index=False, lineterminator="\n")

    customers = clean["customers"].merge(segments[["customer_id", "cluster_name"]], on="customer_id", how="left")
    customers["cluster_name"] = customers.cluster_name.fillna("No purchases")
    for name in ("regions", "products", "marketing", "targets", "orders"):
        save(clean[name], synthetic / f"{name}.csv")
    save(customers, synthetic / "customers.csv")
    years = clean["sales"].merge(clean["orders"][["order_id", "order_date"]], on="order_id")
    for year, part in years.groupby(years.order_date.dt.year):
        save(part.drop(columns="order_date"), synthetic / f"sales_{year}.csv")
    save(predicted, synthetic / "forecast.csv")
    for name, frame in real.items():
        save(frame, real_dir / f"{name}.csv")


def run(raw_folder: Path = RAW, out: Path = PROCESSED, db: Path = DB, report_dir: Path = REPORTS,
        uci: pd.DataFrame | None = None) -> dict:
    """The whole pipeline. Arguments exist so tests can use small folders."""
    quality = cleaning.Quality()
    log.info("1/6 Reading and cleaning SYNTHETIC files")
    clean = cleaning.clean_synthetic(read_raw(raw_folder), quality)
    log.info("2/6 Cleaning REAL UCI data")
    uci_lines = cleaning.clean_uci(cleaning.load_uci() if uci is None else uci, quality)
    real = cleaning.uci_outputs(uci_lines)
    log.info("3/6 Loading SQLite")
    connection = load_database(clean, real, db)
    log.info("4/6 Running analysis queries")
    queries = run_queries(connection)
    log.info("5/6 Segmenting customers and forecasting")
    lines = valid_lines(connection)
    features = analytics.customer_features(lines, lines.order_date.max() + pd.Timedelta(days=1))
    segments, scores, k = analytics.segment_customers(features)
    monthly = lines.groupby(lines.order_date.dt.to_period("M").dt.to_timestamp()).revenue.sum()
    predicted, forecast_scores = analytics.forecast(monthly)
    log.info("6/6 Writing outputs")
    iso_dates(predicted).to_sql("forecast", connection, index=False)
    connection.commit()
    real["uci_quality"] = quality.frame().query("dataset == 'REAL'")[["rule", "rows", "action"]]
    write_processed(clean, real, segments, predicted, out)
    results = {"quality": quality.frame(), "queries": queries, "segments": segments, "k_scores": scores, "k": k,
               "forecast": predicted, "forecast_scores": forecast_scores}
    reports.write_all(results, report_dir)
    connection.close()
    return results


def main() -> int:
    """Command-line entry point."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        results = run()
    except (OSError, ValueError, sqlite3.Error) as error:
        log.error("Pipeline failed: %s", error)
        return 1
    log.info("Clusters: %s | forecast errors: %s", results["k"], json.dumps(results["forecast_scores"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
