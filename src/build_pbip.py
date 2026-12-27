"""Generate dashboard/BusinessPerformance.pbip.

Python has already cleaned the data. Power Query only imports, types, appends
the yearly sales files, merges lookups and shapes the star schema.

Run:  python src/build_pbip.py [--data-folder "C:\\path\\to\\repo\\data"]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from pbip import (Page, Table, card, slicer, text, theme, typed, visual, write_model, write_project,
                  write_report)

ROOT = Path(__file__).resolve().parents[1]
NAME = "BusinessPerformance"
PLACEHOLDER = r"C:\business-performance-intelligence\data"
S = "synthetic\\"
R = "real\\uci_"


def expressions(data_folder: str) -> dict[str, str]:
    """Power Query parameters and reusable functions."""
    meta = 'meta [IsParameterQuery=true, Type="{0}", IsParameterQueryRequired=true]'
    return {
        "DataFolder": f'"{data_folder}" ' + meta.format("Text"),
        "FirstYear": "2023 " + meta.format("Number"),
        "LastYear": "2026 " + meta.format("Number"),
        "fnLoadCsv": '''
            (relativePath as text) as table =>
            let
                File = File.Contents(DataFolder & "\\processed\\" & relativePath),
                Parsed = Csv.Document(File, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
                PromotedHeaders = Table.PromoteHeaders(Parsed, [PromoteAllScalars = true]),
                BlanksAsNull = Table.ReplaceValue(PromotedHeaders, "", null, Replacer.ReplaceValue, Table.ColumnNames(PromotedHeaders))
            in
                BlanksAsNull''',
        "fnCalendar": '''
            (firstDay as date, lastDay as date) as table =>
            let
                Days = List.Dates(firstDay, Duration.Days(lastDay - firstDay) + 1, #duration(1, 0, 0, 0)),
                AsTable = Table.FromList(Days, Splitter.SplitByNothing(), {"Date"}),
                AddedYear = Table.AddColumn(AsTable, "Year", each Date.Year([Date])),
                AddedMonthNo = Table.AddColumn(AddedYear, "MonthNo", each Date.Month([Date])),
                AddedMonth = Table.AddColumn(AddedMonthNo, "Month", each Date.ToText([Date], "MMM", "en-US")),
                AddedYearMonth = Table.AddColumn(AddedMonth, "YearMonth", each Date.ToText([Date], "yyyy-MM", "en-US"))
            in
                AddedYearMonth''',
    }


def tables() -> list[Table]:
    """Model tables with their Power Query code."""
    out: list[Table] = []

    def add(name, columns, steps, final, description, **kwargs):
        """Wrap the steps in let/in, then select and type the model columns."""
        names = ", ".join(f'"{c[0]}"' for c in columns)
        m = (f"let\n{steps},\n    Selected = Table.SelectColumns({final}, {{{names}}}),\n"
             f"    Typed = {typed('Selected', columns)}\nin\n    Typed")
        out.append(Table(name, columns, m, description, **kwargs))

    def csv(name, path, columns, description, **kwargs):
        add(name, columns, f'    Source = fnLoadCsv("{path}")', "Source", description, **kwargs)

    calendar = [("Date", "date"), ("Year", "int"), ("MonthNo", "int"), ("Month", "text", "MonthNo"), ("YearMonth", "text")]
    add("Dim_Date", calendar, "    Source = fnCalendar(#date(FirstYear, 1, 1), #date(LastYear + 1, 2, 28))",
        "Source", "SYNTHETIC. Marked date table, extended to cover the forecast.", date_table="Date")
    csv("Dim_Product", S + "products.csv", [("product_id", "text"), ("product_name", "text"), ("category", "text")],
        "SYNTHETIC. Products.")
    csv("Dim_Customer", S + "customers.csv", [("customer_id", "text"), ("state", "text"), ("segment", "text"),
        ("cluster_name", "text")], "SYNTHETIC. Customers with their K-means cluster.")
    add("Dim_Region", [("region_id", "int"), ("sales_region", "text"), ("country", "text")],
        f'''    Source = fnLoadCsv("{S}regions.csv"),
    OneRowPerRegion = Table.Distinct(Source, {{"region_id"}})''', "OneRowPerRegion", "SYNTHETIC. Sales regions.")

    add("Fact_Sales", [("transaction_id", "text"), ("order_id", "text"), ("order_date", "date"),
                       ("product_id", "text"), ("customer_id", "text"), ("region_id", "int"), ("status", "text"),
                       ("is_sale", "bool"), ("quantity", "int"), ("price", "num"), ("cost", "num"),
                       ("discount", "num"), ("delivery_days", "int")],
        f'''    Years = {{FirstYear .. LastYear}},
    AppendedYears = Table.Combine(List.Transform(Years, each fnLoadCsv("{S}sales_" & Text.From(_) & ".csv"))),
    Orders = Table.Buffer(fnLoadCsv("{S}orders.csv")),
    MergedOrders = Table.NestedJoin(AppendedYears, {{"order_id"}}, Orders, {{"order_id"}}, "o", JoinKind.Inner),
    ExpandedOrders = Table.ExpandTableColumn(MergedOrders, "o", {{"customer_id", "order_date", "delivery_date", "status"}}),
    Products = Table.Buffer(fnLoadCsv("{S}products.csv")),
    MergedProducts = Table.NestedJoin(ExpandedOrders, {{"product_id"}}, Products, {{"product_id"}}, "p", JoinKind.Inner),
    ExpandedProducts = Table.ExpandTableColumn(MergedProducts, "p", {{"price", "cost"}}),
    Customers = Table.Buffer(fnLoadCsv("{S}customers.csv")),
    MergedCustomers = Table.NestedJoin(ExpandedProducts, {{"customer_id"}}, Customers, {{"customer_id"}}, "c", JoinKind.Inner),
    ExpandedCustomers = Table.ExpandTableColumn(MergedCustomers, "c", {{"region_id"}}),
    AddedIsSale = Table.AddColumn(ExpandedCustomers, "is_sale", each [status] = "Delivered" or [status] = "Shipped", type logical),
    AddedDeliveryDays = Table.AddColumn(AddedIsSale, "delivery_days", each if [delivery_date] = null or [status] <> "Delivered" then null else Duration.Days(Date.FromText([delivery_date], [Culture = "en-US"]) - Date.FromText([order_date], [Culture = "en-US"])), Int64.Type)''',
        "AddedDeliveryDays", "SYNTHETIC. One row per sales line.")

    csv("Fact_Marketing", S + "marketing.csv", [("month", "date"), ("region_id", "int"), ("channel", "text"),
        ("spend", "num"), ("conversions", "int")], "SYNTHETIC. Campaign spend and conversions.")
    csv("Fact_Target", S + "targets.csv", [("month", "date"), ("region_id", "int"), ("target_revenue", "num")],
        "SYNTHETIC. Monthly revenue targets by region.")
    csv("Fact_Forecast", S + "forecast.csv", [("month", "date"), ("actual", "num"), ("forecast", "num"),
        ("baseline", "num"), ("lower", "num"), ("upper", "num"), ("period_type", "text")],
        "SYNTHETIC. Forecast produced by the Python pipeline.")
    add("KPI_Selector", [("KPI", "text", "kpi_order"), ("kpi_order", "int")],
        '''    Source = #table({"KPI", "kpi_order"}, {{"Revenue", 1}, {"Gross Profit", 2}, {"Orders", 3}, {"Average Order Value", 4}})''',
        "Source", "Disconnected table that drives the KPI switch.")

    add("Real_Date", calendar, "    Source = fnCalendar(#date(2009, 12, 1), #date(2011, 12, 9))", "Source",
        "REAL UCI. Date table.", date_table="Date")
    csv("Real_Invoice", R + "invoices.csv", [("invoice", "text"), ("invoice_date", "date"), ("customer_id", "int"),
        ("country", "text"), ("items", "int"), ("revenue", "num")], "REAL UCI. One row per valid invoice (GBP).")
    csv("Real_RFM", R + "rfm.csv", [("customer_id", "int"), ("recency_days", "int"), ("frequency", "int"),
        ("monetary", "num"), ("segment", "text")], "REAL UCI. Recency, frequency, monetary segments.")
    csv("Real_Cohort", R + "cohort.csv", [("cohort_month", "text"), ("months_since", "int"), ("customers", "int"),
        ("cohort_size", "int")], "REAL UCI. Customers returning by cohort.")
    csv("Real_Quality", R + "quality.csv", [("rule", "text"), ("rows", "int"), ("action", "text")],
        "REAL UCI. Cleaning log from the pipeline.")

    out.append(Table("_Measures", [("placeholder", "text")],
                     'let\n    Source = #table(type table [placeholder = text], {})\nin\n    Source',
                     "All measures, grouped in display folders.", measures=measures()))
    return out


def measures() -> list[tuple]:
    """DAX measures: (name, expression, format, folder, description)."""
    sales = "FILTER(Fact_Sales, Fact_Sales[is_sale])"
    buyers = "CALCULATETABLE(VALUES(Fact_Sales[customer_id]), Fact_Sales[is_sale] = TRUE())"
    past_days = '''VAR LastSale = CALCULATE(MAX(Fact_Sales[order_date]), REMOVEFILTERS())
VAR Days = FILTER(VALUES(Dim_Date[Date]), Dim_Date[Date] <= LastSale)'''
    whole = "NOT ISFILTERED(Dim_Product) && NOT ISFILTERED(Dim_Customer)"
    s, p, c, m, f, k, r = "Sales", "Products", "Customers", "Marketing and targets", "Forecast", "Time comparison", "Real UCI"
    return [
        ("Revenue", f"SUMX({sales}, Fact_Sales[quantity] * Fact_Sales[price] * (1 - Fact_Sales[discount]))", "money", s, "Delivered and shipped revenue after discount (USD)."),
        ("COGS", f"SUMX({sales}, Fact_Sales[quantity] * Fact_Sales[cost])", "money", s, "Cost of goods sold."),
        ("Gross Profit", "[Revenue] - [COGS]", "money", s, "Revenue less cost of goods."),
        ("Gross Margin %", "DIVIDE([Gross Profit], [Revenue])", "pct", s, "Gross profit / revenue."),
        ("Net Profit", f"IF({whole}, [Gross Profit] - [Marketing Spend])", "money", s,
         "Gross profit less marketing. Blank when filtered by product or customer, because marketing has neither."),
        ("Net Margin %", "DIVIDE([Net Profit], [Revenue])", "pct", s, "Net profit / revenue."),
        ("Orders", "CALCULATE(DISTINCTCOUNT(Fact_Sales[order_id]), Fact_Sales[is_sale] = TRUE())", "int", s, "Orders with a sale."),
        ("Average Order Value", "DIVIDE([Revenue], [Orders])", "dec", s, "Revenue per order."),
        ("Units", f"SUMX({sales}, Fact_Sales[quantity])", "int", s, "Units sold."),
        ("Return Rate %", 'DIVIDE(CALCULATE(COUNTROWS(Fact_Sales), Fact_Sales[status] = "Returned"), COUNTROWS(Fact_Sales))', "pct", s, "Returned lines / all lines."),
        ("Avg Delivery Days", "AVERAGEX(FILTER(Fact_Sales, NOT ISBLANK(Fact_Sales[delivery_days])), Fact_Sales[delivery_days])", "dec", s, "Order to delivery, per line."),
        ("Selected KPI", '''
            SWITCH(SELECTEDVALUE(KPI_Selector[KPI], "Revenue"),
                "Revenue", [Revenue],
                "Gross Profit", [Gross Profit],
                "Orders", [Orders],
                "Average Order Value", [Average Order Value])''',
         '=IF(SELECTEDVALUE(KPI_Selector[KPI]) = "Average Order Value", "#,0.00", "#,0")', s, "KPI chosen in the slicer."),
        ("Revenue PM", "IF(HASONEVALUE(Dim_Date[YearMonth]), CALCULATE([Revenue], DATEADD(Dim_Date[Date], -1, MONTH)))", "money", k, "Previous month."),
        ("Revenue MoM %", "IF(NOT ISBLANK([Revenue]) && NOT ISBLANK([Revenue PM]), DIVIDE([Revenue] - [Revenue PM], [Revenue PM]))", "pct", k, "Month-over-month growth."),
        ("Revenue PY", f"{past_days}\nRETURN\n    CALCULATE([Revenue], SAMEPERIODLASTYEAR(Days))", "money", k,
         "Same days a year earlier, stopping at the last sale date."),
        ("Revenue YoY %", "DIVIDE([Revenue] - [Revenue PY], [Revenue PY])", "pct", k, "Year-over-year growth."),
        ("Revenue YTD", "CALCULATE([Revenue], DATESYTD(Dim_Date[Date]))", "money", k, "Running total in the year."),
        ("Revenue Running Total", '''
            VAR PeriodEnd = MAX(Dim_Date[Date])
            RETURN
                CALCULATE([Revenue], FILTER(ALL(Dim_Date), Dim_Date[Date] <= PeriodEnd))''', "money", k, "Running total since the start."),
        ("Product Profit Rank", "IF(HASONEVALUE(Dim_Product[product_name]), RANKX(ALLSELECTED(Dim_Product[product_name], Dim_Product[category]), [Gross Profit], , DESC))", "int", p, "1 = most profitable product."),
        ("Top 10 Product Profit", "IF([Product Profit Rank] <= 10, [Gross Profit])", "money", p, "Gross profit, only for the ten best products."),
        ("Bottom 10 Product Profit", '''
            IF(HASONEVALUE(Dim_Product[product_name])
                && RANKX(ALLSELECTED(Dim_Product[product_name], Dim_Product[category]), [Gross Profit], , ASC) <= 10, [Gross Profit])''', "money", p, "Gross profit, only for the ten weakest products."),
        ("Share of Gross Profit", "DIVIDE([Gross Profit], CALCULATE([Gross Profit], ALL(Dim_Product)))", "pct", p, "Share of all products."),
        ("Customers", "CALCULATE(DISTINCTCOUNT(Fact_Sales[customer_id]), Fact_Sales[is_sale] = TRUE())", "int", c, "Customers who bought."),
        ("Revenue per Customer", "DIVIDE([Revenue], [Customers])", "dec", c, "Average revenue per buying customer."),
        ("Repeat Customers", f"COUNTROWS(FILTER({buyers}, [Orders] >= 2))", "int", c, "Customers with two or more orders."),
        ("Repeat Rate %", "DIVIDE([Repeat Customers], [Customers])", "pct", c, "Repeat / all customers."),
        ("Avg Lifetime Value", f"CALCULATE(AVERAGEX({buyers}, [Gross Profit]), REMOVEFILTERS(Dim_Date))", "dec", c,
         "Average historical gross profit per customer (not a prediction)."),
        ("Retention %", f'''
            VAR BuyersNow = {buyers}
            VAR BuyersBefore = CALCULATETABLE({buyers}, SAMEPERIODLASTYEAR(Dim_Date[Date]))
            RETURN
                DIVIDE(COUNTROWS(INTERSECT(BuyersBefore, BuyersNow)), COUNTROWS(BuyersBefore))''', "pct", c,
         "Share of last year's customers who bought again. Select a full year."),
        ("Marketing Spend", "SUM(Fact_Marketing[spend])", "money", m, "Campaign spend."),
        ("Conversions", "SUM(Fact_Marketing[conversions])", "int", m, "Campaign conversions."),
        ("Cost per Conversion", "DIVIDE([Marketing Spend], [Conversions])", "dec", m, "Spend / conversions."),
        ("Target Revenue", f"IF({whole}, SUM(Fact_Target[target_revenue]))", "money", m, "Target for the period."),
        ("Actual to Date Target", f'''{past_days}
RETURN
    CALCULATE([Target Revenue], KEEPFILTERS(Days))''', "money", m, "Target only for days that have happened."),
        ("Target Attainment %", "DIVIDE([Revenue], [Actual to Date Target])", "pct", m, "Revenue / target to date."),
        ("Region Attainment Rank", "IF(HASONEVALUE(Dim_Region[sales_region]) && NOT ISBLANK([Target Attainment %]), RANKX(ALL(Dim_Region[sales_region]), [Target Attainment %], , DESC))", "int", m, "1 = best against target."),
        ("Actual Revenue (series)", "SUM(Fact_Forecast[actual])", "money", f, "Actual monthly revenue."),
        ("Forecast Revenue", "SUM(Fact_Forecast[forecast])", "money", f, "Model forecast."),
        ("Forecast Lower", "SUM(Fact_Forecast[lower])", "money", f, "Lower planning bound."),
        ("Forecast Upper", "SUM(Fact_Forecast[upper])", "money", f, "Upper planning bound."),
        ("Next Quarter Forecast", 'CALCULATE([Forecast Revenue], Fact_Forecast[period_type] = "Forecast")', "money", f, "Dec 2026 to Feb 2027."),
        ("Forecast Error %", '''
            AVERAGEX(
                FILTER(Fact_Forecast, Fact_Forecast[period_type] = "Test"),
                DIVIDE(ABS(Fact_Forecast[actual] - Fact_Forecast[forecast]), Fact_Forecast[actual]))''', "pct", f, "MAPE on the six test months."),
        ("Baseline Error %", '''
            AVERAGEX(
                FILTER(Fact_Forecast, Fact_Forecast[period_type] = "Test"),
                DIVIDE(ABS(Fact_Forecast[actual] - Fact_Forecast[baseline]), Fact_Forecast[actual]))''', "pct", f, "Same month last year."),
        ("Real Revenue", "SUM(Real_Invoice[revenue])", "money", r, "REAL. Revenue (GBP)."),
        ("Real Invoices", "COUNTROWS(Real_Invoice)", "int", r, "REAL. Valid invoices."),
        ("Real Customers", "DISTINCTCOUNTNOBLANK(Real_Invoice[customer_id])", "int", r, "REAL. Identified customers."),
        ("Real Average Invoice", "DIVIDE([Real Revenue], [Real Invoices])", "dec", r, "REAL. Revenue per invoice."),
        ("Real Revenue PY", "CALCULATE([Real Revenue], SAMEPERIODLASTYEAR(Real_Date[Date]))", "money", r, "REAL. Same period last year."),
        ("Real RFM Customers", "COUNTROWS(Real_RFM)", "int", r, "REAL. Customers in the segment."),
        ("Real RFM Revenue", "SUM(Real_RFM[monetary])", "money", r, "REAL. Revenue of identified customers."),
        ("Real RFM Revenue Share", "DIVIDE([Real RFM Revenue], CALCULATE([Real RFM Revenue], ALL(Real_RFM)))", "pct", r, "REAL. Segment share."),
        ("Real Retention %", "DIVIDE(SUM(Real_Cohort[customers]), SUM(Real_Cohort[cohort_size]))", "pct", r, "REAL. Returning share."),
    ]


def relationships() -> list[tuple]:
    """Star-schema links."""
    links = [("Fact_Sales.order_date", "Dim_Date.Date", True), ("Fact_Sales.product_id", "Dim_Product.product_id", True),
             ("Fact_Sales.customer_id", "Dim_Customer.customer_id", True),
             ("Fact_Sales.region_id", "Dim_Region.region_id", True),
             ("Fact_Marketing.month", "Dim_Date.Date", True), ("Fact_Marketing.region_id", "Dim_Region.region_id", True),
             ("Fact_Target.month", "Dim_Date.Date", True), ("Fact_Target.region_id", "Dim_Region.region_id", True),
             ("Fact_Forecast.month", "Dim_Date.Date", True), ("Real_Invoice.invoice_date", "Real_Date.Date", True)]
    return links


def header(title: str) -> list:
    """Page title and the three shared slicers."""
    return [text((16, 8, 640, 48), f"SYNTHETIC DATA  |  {title}", 18),
            slicer((722, 6, 150, 62), "Dim_Date.Year", "Year", sync="year", selected="2026L"),
            slicer((888, 6, 180, 62), "Dim_Region.sales_region", "Region", sync="region"),
            slicer((1084, 6, 180, 62), "Dim_Product.category", "Category", sync="category")]


def cards(items: list[tuple[str, str]], y: int = 76) -> list:
    """A row of KPI cards."""
    width = (1248 - 12 * (len(items) - 1)) // len(items)
    large = {"Revenue", "Revenue YTD", "Gross Profit", "Actual to Date Target", "Next Quarter Forecast", "Real Revenue"}
    exact = {"Real Invoices"}
    return [card((16 + i * (width + 12), y, width, 96), m, title, millions=m in large, exact=m in exact)
            for i, (m, title) in enumerate(items)]


def pages() -> list[Page]:
    """The seven report pages."""
    L, M, Rx, W = 16, 437, 858, 406
    known = ("Dim_Region.sales_region", "'Unknown'")
    ym = ("Dim_Date.YearMonth", "Ascending")
    executive = Page("executive", "1 Executive Summary", header("Executive Summary") + cards([
        ("Revenue", "Revenue (USD)"), ("Net Profit", "Net profit (no category split)"), ("Net Margin %", "Net margin"),
        ("Orders", "Orders"), ("Average Order Value", "Average order value"), ("Revenue YoY %", "Revenue vs last year")]) + [
        visual("lineChart", (L, 184, 827, 260), {"Category": ["Dim_Date.YearMonth"], "Y": ["[Revenue]", "[Revenue PY]"]},
               "Revenue against the same month last year", sort=ym),
        visual("clusteredBarChart", (Rx, 184, W, 260), {"Category": ["Dim_Region.sales_region"],
               "Y": ["[Target Attainment %]"]}, "Target attainment by region", sort=("[Target Attainment %]", "Descending"),
               exclude=known),
        slicer((L, 456, 220, 72), "KPI_Selector.KPI", "Choose a KPI", selected="'Revenue'", single=True),
        visual("clusteredColumnChart", (L, 536, 617, 172), {"Category": ["Dim_Product.category"], "Y": ["[Selected KPI]"]},
               "Selected KPI by category", sort=("[Selected KPI]", "Descending")),
        visual("tableEx", (647, 456, 617, 252), {"Values": ["Dim_Region.sales_region", "[Revenue]", "[Gross Profit]",
               "[Net Profit]", "[Gross Margin %]"]}, "Regions", sort=("[Revenue]", "Descending"))])

    sales = Page("sales", "2 Sales Analytics", header("Sales Analytics") + cards([
        ("Revenue", "Revenue"), ("Units", "Units sold"), ("Revenue YTD", "Year to date"),
        ("Return Rate %", "Return rate"), ("Avg Delivery Days", "Delivery days")]) + [
        visual("clusteredColumnChart", (L, 184, 827, 260), {"Category": ["Dim_Date.YearMonth"], "Y": ["[Revenue]"]},
               "Monthly revenue", sort=ym),
        visual("clusteredBarChart", (Rx, 184, W, 260), {"Category": ["Dim_Product.product_name"],
               "Y": ["[Revenue]"]}, "Revenue by product", sort=("[Revenue]", "Descending")),
        visual("lineChart", (L, 456, 617, 252), {"Category": ["Dim_Date.YearMonth"], "Y": ["[Revenue MoM %]"]},
               "Month-over-month growth", sort=ym),
        visual("tableEx", (647, 456, 617, 252), {"Values": ["Dim_Date.YearMonth", "[Revenue]", "[Revenue PM]",
               "[Revenue MoM %]", "[Revenue Running Total]"]}, "Monthly detail")])

    products = Page("products", "3 Product Analytics", header("Product Analytics") + cards([
        ("Gross Profit", "Gross profit"), ("Gross Margin %", "Gross margin"), ("Revenue", "Revenue"), ("Units", "Units")]) + [
        visual("clusteredBarChart", (L, 184, W, 300), {"Category": ["Dim_Product.product_name"],
               "Y": ["[Top 10 Product Profit]"]}, "Top 10 products by gross profit", sort=("[Top 10 Product Profit]", "Descending")),
        visual("clusteredBarChart", (M, 184, W, 300), {"Category": ["Dim_Product.product_name"],
               "Y": ["[Bottom 10 Product Profit]"]}, "Bottom 10 products by gross profit", sort=("[Bottom 10 Product Profit]", "Ascending")),
        visual("clusteredColumnChart", (Rx, 184, W, 300), {"Category": ["Dim_Product.category"],
               "Y": ["[Gross Margin %]"]}, "Gross margin by category", sort=("[Gross Margin %]", "Descending")),
        visual("tableEx", (L, 496, 617, 212), {"Values": ["Dim_Product.category", "[Revenue]", "[Gross Profit]",
               "[Gross Margin %]", "[Share of Gross Profit]"]}, "Category comparison", sort=("[Gross Profit]", "Descending")),
        visual("tableEx", (647, 496, 617, 212), {"Values": ["Dim_Product.product_name", "Dim_Product.category",
               "[Gross Profit]", "[Product Profit Rank]"]}, "All products ranked", sort=("[Gross Profit]", "Descending"))])

    customers = Page("customers", "4 Customer Analytics", header("Customer Analytics") + cards([
        ("Customers", "Customers"), ("Repeat Rate %", "Repeat customer rate"), ("Revenue per Customer", "Revenue per customer"),
        ("Avg Lifetime Value", "Avg lifetime gross profit"), ("Retention %", "Retention vs last year")]) + [
        visual("clusteredBarChart", (L, 184, W, 256), {"Category": ["Dim_Customer.cluster_name"],
               "Y": ["[Revenue]"]}, "Revenue by K-means segment", sort=("[Revenue]", "Descending")),
        visual("donutChart", (M, 184, W, 256), {"Category": ["Dim_Customer.segment"], "Y": ["[Revenue]"]},
               "Revenue by business segment"),
        visual("clusteredColumnChart", (Rx, 184, W, 256), {"Category": ["Dim_Customer.cluster_name"],
               "Y": ["[Customers]"]}, "Customers by segment", sort=("[Customers]", "Descending")),
        visual("tableEx", (L, 452, 617, 256), {"Values": ["Dim_Customer.customer_id", "Dim_Customer.segment",
               "[Orders]", "[Revenue]", "[Gross Profit]"]}, "Customers by revenue", sort=("[Revenue]", "Descending")),
        visual("tableEx", (647, 452, 617, 256), {"Values": ["Dim_Customer.cluster_name", "[Customers]",
               "[Repeat Rate %]", "[Revenue per Customer]", "[Avg Lifetime Value]"]}, "Segment comparison",
               sort=("[Revenue per Customer]", "Descending"))])

    regional = Page("regional", "5 Regional Analytics", header("Regional Analytics") + cards([
        ("Revenue", "Revenue"), ("Actual to Date Target", "Target to date"), ("Target Attainment %", "Attainment"),
        ("Marketing Spend", "Marketing spend"), ("Cost per Conversion", "Cost per conversion")]) + [
        visual("clusteredColumnChart", (L, 184, 617, 260), {"Category": ["Dim_Region.sales_region"],
               "Y": ["[Revenue]", "[Actual to Date Target]"]}, "Revenue against target", sort=("[Revenue]", "Descending"),
               exclude=known),
        visual("clusteredColumnChart", (647, 184, 617, 260), {"Category": ["Dim_Region.sales_region"],
               "Y": ["[Gross Profit]", "[Net Profit]"]}, "Profitability", sort=("[Gross Profit]", "Descending"), exclude=known),
        visual("tableEx", (L, 456, 1248, 252), {"Values": ["Dim_Region.sales_region", "[Revenue]", "[Revenue YoY %]",
               "[Target Attainment %]", "[Region Attainment Rank]", "[Net Profit]", "[Conversions]",
               "[Cost per Conversion]", "[Avg Delivery Days]"]}, "Market comparison",
               sort=("[Target Attainment %]", "Descending"))])

    advice_file = ROOT / "reports" / "recommendations.json"
    advice = json.loads(advice_file.read_text(encoding="utf-8")) if advice_file.exists() else []
    notes = [text((652, 184 + i * 86, 612, 84), f"{i + 1}. {a['action']} {a['evidence']}", 10, False)
             for i, a in enumerate(advice[:6])]
    outlook = Page("forecast", "6 Forecasting and Insights", [
        text((16, 8, 900, 48), "SYNTHETIC DATA  |  Forecasting and Insights", 18)] + cards([
        ("Next Quarter Forecast", "Next quarter forecast (USD)"), ("Forecast Error %", "Error on 6 test months"),
        ("Baseline Error %", "Baseline error (same month last year)")], 64) + [
        visual("lineChart", (16, 172, 624, 300), {"Category": ["Fact_Forecast.month"], "Y": ["[Actual Revenue (series)]",
               "[Forecast Revenue]", "[Forecast Lower]", "[Forecast Upper]"]}, "Actual, test and forecast (monthly)",
               sort=("Fact_Forecast.month", "Ascending")),
        visual("lineChart", (16, 484, 624, 224), {"Category": ["Dim_Date.YearMonth"],
               "Y": ["[Revenue]", "[Actual to Date Target]"]}, "Revenue against target by month, 2025-2026", sort=ym,
               exclude=("Dim_Date.Year", ("2023L", "2024L")))] + notes)

    real = Page("real", "7 REAL Case Study (UCI)", [
        text((16, 8, 960, 44), "REAL DATA (UCI Online Retail II)  |  UK online retailer, Dec 2009 - Dec 2011, GBP", 16,
             color="#8A3B12"),
        slicer((1084, 6, 180, 62), "Real_Date.Year", "Year")] + cards([
        ("Real Revenue", "Revenue (GBP)"), ("Real Invoices", "Invoices"), ("Real Customers", "Identified customers"),
        ("Real Average Invoice", "Average invoice")], 72) + [
        visual("lineChart", (16, 180, 624, 200), {"Category": ["Real_Date.YearMonth"], "Y": ["[Real Revenue]"]},
               "Monthly revenue (Dec 2011 has 9 days)", sort=("Real_Date.YearMonth", "Ascending")),
        visual("clusteredBarChart", (652, 180, 300, 200), {"Category": ["Real_RFM.segment"],
               "Y": ["[Real RFM Revenue Share]"]}, "RFM: revenue share", sort=("[Real RFM Revenue Share]", "Descending")),
        visual("clusteredBarChart", (964, 180, 300, 200), {"Category": ["Real_RFM.segment"],
               "Y": ["[Real RFM Customers]"]}, "RFM: customers", sort=("[Real RFM Customers]", "Descending")),
        visual("pivotTable", (16, 392, 824, 316), {"Rows": ["Real_Cohort.cohort_month"],
               "Columns": ["Real_Cohort.months_since"], "Values": ["[Real Retention %]"]},
               "Cohort retention: share returning N months after first purchase"),
        visual("tableEx", (852, 392, 412, 316), {"Values": ["Real_Quality.rule", "Real_Quality.rows",
               "Real_Quality.action"]}, "Cleaning applied")])
    return [executive, sales, products, customers, regional, outlook, real]


def build(data_folder: str = PLACEHOLDER, root: Path = ROOT / "dashboard") -> None:
    """Write the whole Power BI project."""
    (root / f"{NAME}.SemanticModel").mkdir(parents=True, exist_ok=True)
    write_model(root / f"{NAME}.SemanticModel", NAME, tables(), relationships(), expressions(data_folder))
    write_report(root / f"{NAME}.Report", NAME, pages(), theme("BusinessTheme"))
    write_project(root, NAME)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-folder", default=PLACEHOLDER)
    build(parser.parse_args().data_folder)
    print("Power BI project written to dashboard/")
