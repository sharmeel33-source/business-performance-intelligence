"""Data-quality report, management recommendations, Excel summary and PDF report."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = "1F2A44"
SYNTHETIC_NOTE = "SYNTHETIC data about a fictional retailer. Not real company findings."


def recommendations(results: dict) -> list[dict]:
    """Each recommendation is built from a query result and cites its number."""
    q, scores = results["queries"], results["forecast_scores"]
    region = q["region_performance"].iloc[-1]
    category = q["category_comparison"]
    weakest = category.loc[category.gross_margin_pct.idxmin()]
    best = category.iloc[0]
    segments = results["segments"]
    active = segments[segments.cluster_name == "Active, high spend"]
    lapsed = segments[segments.cluster_name == "Lapsed, high spend"]
    bottom = q["top_and_low_products"].query("list == 'Bottom 10'")
    return [
        {"action": f"Review the {region.sales_region} sales plan.",
         "evidence": f"Lowest target attainment: {region.attainment_pct:.1f}% over the latest 12 months.",
         "query": "region_performance"},
        {"action": f"Review discounting and pricing in {best.category}.",
         "evidence": f"It brings {best.share_of_profit_pct:.1f}% of gross profit; the lowest category margin is "
                     f"{weakest.gross_margin_pct:.1f}% ({weakest.category}).",
         "query": "category_comparison"},
        {"action": "Keep the active, high-spending customers with a loyalty offer.",
         "evidence": f"{len(active):,} customers ({len(active) / len(segments):.1%}) bring "
                     f"{active.monetary.sum() / segments.monetary.sum():.1%} of revenue (all years, 2023-2026).",
         "query": "K-means segments"},
        {"action": "Run a win-back campaign for high spenders who stopped buying.",
         "evidence": f"{len(lapsed):,} lapsed high-spend customers were worth "
                     f"{lapsed.monetary.sum():,.0f} USD of revenue over 2023-2026.",
         "query": "K-means segments"},
        {"action": "Review whether the weakest products should stay in the range.",
         "evidence": f"The bottom 10 products earned {bottom.gross_profit.sum():,.0f} USD gross profit in 12 months.",
         "query": "top_and_low_products"},
        {"action": "Plan next quarter's stock around the forecast, with a margin for error.",
         "evidence": f"Forecast revenue for Dec 2026 - Feb 2027: {scores['next_quarter_total']:,.0f} USD; "
                     f"error on the 6 test months: {scores['mape_' + scores['chosen']]:.1%}.",
         "query": "forecast"},
    ]


def quality_report(quality: pd.DataFrame, folder: Path) -> None:
    """Data-quality report as Markdown and CSV."""
    lines = ["# Data-quality report", "", "Produced by the pipeline. SYNTHETIC and REAL are listed separately.", ""]
    for dataset in ("SYNTHETIC", "REAL"):
        lines += [f"## {dataset}", "", "| Table | Rule | Rows | Action |", "|---|---|---|---|"]
        lines += [f"| {r.table} | {r.rule} | {r.rows:,} | {r.action} |"
                  for r in quality[quality.dataset == dataset].itertuples()]
        lines.append("")
    (folder / "data_quality.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    quality.to_csv(folder / "data_quality.csv", index=False, lineterminator="\n")


def _sheet(book: Workbook, title: str, frame: pd.DataFrame, note: str):
    """Add one formatted sheet."""
    sheet = book.create_sheet(title)
    sheet.append([note])
    sheet["A1"].font = Font(italic=True, color="8A3B12")
    sheet.append(list(frame.columns))
    for cell in sheet[2]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(horizontal="center")
    for row in frame.itertuples(index=False):
        sheet.append([None if pd.isna(v) else v for v in row])
    for index, column in enumerate(frame.columns, 1):
        letter = sheet.cell(row=2, column=index).column_letter
        width = max([len(str(column))] + [len(str(v)) for v in frame[column].head(200)])
        sheet.column_dimensions[letter].width = min(width + 3, 40)
        if pd.api.types.is_float_dtype(frame[column]):
            for cell in sheet[letter][2:]:
                cell.number_format = "#,##0.00"
    sheet.freeze_panes = "A3"
    return sheet


def excel_summary(results: dict, path: Path) -> None:
    """Formatted Excel workbook with one sheet per topic."""
    q = results["queries"]
    book = Workbook()
    book.remove(book.active)
    real = "REAL data: UCI Online Retail II (GBP). No costs, so no profit."
    _sheet(book, "Annual summary", q["annual_summary"], SYNTHETIC_NOTE)
    monthly = _sheet(book, "Monthly sales", q["monthly_growth"], SYNTHETIC_NOTE)
    chart = LineChart()
    chart.title, chart.width, chart.height = "Monthly revenue (SYNTHETIC)", 24, 9
    chart.add_data(Reference(monthly, min_col=2, min_row=2, max_row=monthly.max_row), titles_from_data=True)
    chart.set_categories(Reference(monthly, min_col=1, min_row=3, max_row=monthly.max_row))
    chart.x_axis.delete = chart.y_axis.delete = False
    monthly.add_chart(chart, "H3")
    _sheet(book, "Products", q["top_and_low_products"], SYNTHETIC_NOTE)
    _sheet(book, "Regions", q["region_performance"], SYNTHETIC_NOTE)
    _sheet(book, "Customers", q["segment_value"], SYNTHETIC_NOTE)
    _sheet(book, "Forecast", results["forecast"].assign(month=lambda f: f.month.dt.strftime("%Y-%m")), SYNTHETIC_NOTE)
    _sheet(book, "REAL RFM", q["real_rfm_segments"], real)
    _sheet(book, "REAL retention", q["real_retention"], real)
    book.save(path)


def _chart(path: Path, title: str, draw) -> Image:
    """Draw a chart to PNG and return it for the PDF."""
    figure, axis = plt.subplots(figsize=(8, 3.1), dpi=150)
    draw(axis)
    axis.set_title(title, fontsize=10)
    axis.spines[["top", "right"]].set_visible(False)
    axis.tick_params(labelsize=7)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return Image(str(path), width=17 * cm, height=17 * cm * 3.1 / 8)


def _table(frame: pd.DataFrame) -> Table:
    """A styled PDF table."""
    data = [list(frame.columns)] + [[f"{v:,.2f}" if isinstance(v, float) else str(v) for v in row]
                                    for row in frame.itertuples(index=False)]
    table = Table(data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + NAVY)), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7), ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
        ("ALIGN", (1, 1), (-1, -1), "RIGHT")]))
    return table


def pdf_report(results: dict, advice: list[dict], path: Path) -> None:
    """Business insights report as a PDF."""
    q, scores = results["queries"], results["forecast_scores"]
    styles = getSampleStyleSheet()
    p = lambda text, style="BodyText": Paragraph(text, styles[style])
    images = path.parent / "charts"
    images.mkdir(exist_ok=True)
    monthly = q["monthly_growth"]
    predicted = results["forecast"]
    real = q["real_monthly_sales"]

    def forecast_plot(axis):
        axis.plot(predicted.month, predicted.actual, label="Actual")
        axis.plot(predicted.month, predicted.forecast, label="Forecast", linestyle="--")
        axis.fill_between(predicted.month, predicted.lower, predicted.upper, alpha=0.2)
        axis.legend(fontsize=7)

    def monthly_plot(frame, label):
        def draw(axis):
            axis.bar(frame.year_month, frame.revenue)
            axis.set_xticks(range(0, len(frame), 6))
            axis.set_ylabel(label, fontsize=7)
        return draw

    story = [
        p("Business Performance Insights", "Title"), p(f"<b>{SYNTHETIC_NOTE}</b> Currency: USD."),
        p("Annual summary", "Heading2"), _table(q["annual_summary"]), Spacer(1, 8),
        _chart(images / "monthly.png", "Monthly revenue (SYNTHETIC)", monthly_plot(monthly, "USD")),
        p("Regions, latest 12 months", "Heading2"),
        _table(q["region_performance"].drop(columns=["cost_per_conversion", "attainment_rank"])),
        p("Categories, latest 12 months", "Heading2"), _table(q["category_comparison"]), PageBreak(),
        p("Forecast", "Heading2"),
        p(f"Tested on {scores['holdout_months']} months the model did not see: Holt-Winters error "
          f"{scores['mape_holt_winters']:.1%}, same-month-last-year baseline {scores['mape_seasonal_naive']:.1%}. "
          f"{'Holt-Winters' if scores['chosen'] == 'holt_winters' else 'The baseline method'} is used. December, the peak month, was not among the test months."),
        _chart(images / "forecast.png", "Actual and forecast revenue (SYNTHETIC)", forecast_plot),
        p("Recommendations", "Heading2"),
    ]
    story += [p(f"{i}. <b>{r['action']}</b> {r['evidence']} <i>(source: {r['query']})</i>")
              for i, r in enumerate(advice, 1)]
    story += [PageBreak(), p("REAL data case study: UCI Online Retail II", "Title"),
              p("REAL transactions from a UK online retailer, December 2009 to December 2011, in GBP. "
                "No costs are available, so no profit is reported. Chen, D. (2012), CC BY 4.0."),
              _chart(images / "real_monthly.png", "Monthly revenue (REAL, GBP; Dec 2011 has 9 days)",
                     monthly_plot(real, "GBP")),
              p("RFM segments", "Heading2"), _table(q["real_rfm_segments"]),
              p("Cohort retention", "Heading2"), _table(q["real_retention"])]
    SimpleDocTemplate(str(path), pagesize=A4, title="Business Performance Insights",
                      author="Mohammed Sharmeel").build(story)


def write_all(results: dict, folder: Path) -> None:
    """Write every report file."""
    (folder / "query_results").mkdir(parents=True, exist_ok=True)
    for name, frame in results["queries"].items():
        frame.to_csv(folder / "query_results" / f"{name}.csv", index=False, lineterminator="\n")
    results["k_scores"].round(6).to_csv(folder / "cluster_scores.csv", index=False, lineterminator="\n")
    results["segments"].groupby("cluster_name").agg(
        customers=("customer_id", "count"), median_recency_days=("recency_days", "median"),
        median_orders=("frequency", "median"), median_revenue=("monetary", "median"),
        total_revenue=("monetary", "sum")).round(2).sort_values("median_revenue", ascending=False).to_csv(
        folder / "cluster_profile.csv", lineterminator="\n")
    (folder / "forecast_scores.json").write_text(json.dumps(results["forecast_scores"], indent=1), encoding="utf-8", newline="\n")
    advice = recommendations(results)
    (folder / "recommendations.json").write_text(json.dumps(advice, indent=1), encoding="utf-8", newline="\n")
    quality_report(results["quality"], folder)
    excel_summary(results, folder / "business_summary.xlsx")
    pdf_report(results, advice, folder / "business_insights_report.pdf")
