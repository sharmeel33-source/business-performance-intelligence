# Technical guide: Business Performance Intelligence System

Every example below is copied from the project files. SYNTHETIC unless marked REAL. Sample results come from `reports/` and `documentation/KPI_VERIFICATION.md`.

## Skills map

| Skill | Business question | Where |
|---|---|---|
| CTE, INNER JOIN, window SUM, LAG, LEAD | How do sales move? | `sql/analysis_queries.sql` annual_summary, monthly_growth |
| LEFT JOIN, RANK, COALESCE | Best and worst products | top_and_low_products |
| ROW_NUMBER | Top three products per category | top_products_per_category |
| DENSE_RANK, CASE | Which regions underperform? | region_performance |
| GROUP BY, HAVING, subquery | Customer segment value, category share | segment_value, category_comparison |
| Self LEFT JOIN, date functions | Retention, gaps between orders | yearly_retention, days_between_orders |
| Views | One definition of a sale | `sql/schema.sql` v_sales |
| Pandas cleaning and validation | Can the data be trusted? | `src/cleaning.py` |
| K-means, silhouette | Which customer groups exist? | `src/analytics.py` |
| Time-series forecast and baseline | What may next quarter bring? | `src/analytics.py` |
| SUMX, FILTER, DIVIDE, DISTINCTCOUNT | Core KPIs | measures Revenue, Orders, Net Profit |
| DATEADD, SAMEPERIODLASTYEAR, DATESYTD, ALL | Comparisons over time | folder Time comparison |
| RANKX | Product and region rank | Product Profit Rank, Region Attainment Rank |
| CALCULATETABLE, AVERAGEX, INTERSECT, REMOVEFILTERS | Repeat, retention, lifetime value | folder Customers |
| SWITCH, SELECTEDVALUE | Reader picks the KPI | Selected KPI |
| M functions, parameters, append, merge, conditional column | Load and shape the model | `expressions.tmdl`, `Fact_Sales.tmdl` |
| Star schema, marked date table | Slice by date, product, customer, region | semantic model |
| Excel and PDF automation | Share results | `src/reports.py` |

## SQL

### One definition of a sale

`sql/schema.sql`

```sql
CREATE VIEW v_sales AS
SELECT s.transaction_id, s.order_id, o.order_date, substr(o.order_date, 1, 7) AS year_month,
       o.customer_id, c.segment, c.region_id, s.product_id, p.product_name, p.category,
       s.quantity,
       s.quantity * p.price * (1 - s.discount) AS revenue,
       s.quantity * p.cost                     AS cost,
       s.quantity * p.price * (1 - s.discount) - s.quantity * p.cost AS gross_profit
FROM sales s
INNER JOIN orders o    ON o.order_id = s.order_id
INNER JOIN products p  ON p.product_id = s.product_id
INNER JOIN customers c ON c.customer_id = o.customer_id
WHERE o.status IN ('Delivered', 'Shipped');
```

**What it does:** Joins lines to orders, products and customers and computes revenue, cost and profit.

**Why this way:** Every query uses the same rule, so they cannot disagree.

**Sample result:** Revenue 2025: 3,956,360.93.

### Growth with window functions

`sql/analysis_queries.sql`

```sql
-- Question: how are sales moving month to month and against last year?
WITH monthly AS (SELECT year_month, SUM(revenue) AS revenue FROM v_sales GROUP BY year_month)
SELECT year_month, ROUND(revenue, 2) AS revenue,
       ROUND(100 * (revenue / LAG(revenue) OVER w - 1), 2) AS mom_pct,
       ROUND(100 * (revenue / LAG(revenue, 12) OVER w - 1), 2) AS yoy_pct,
       ROUND(SUM(revenue) OVER (PARTITION BY substr(year_month, 1, 4) ORDER BY year_month), 2) AS year_to_date,
       ROUND(100 * (LEAD(revenue) OVER w / revenue - 1), 2) AS next_month_change_pct
FROM monthly
WINDOW w AS (ORDER BY year_month)
ORDER BY year_month;
```

**What it does:** Month-on-month, year-on-year, year-to-date and next-month change.

**Why this way:** LAG and LEAD compare rows without self-joins.

**Sample result:** Nov 2026: 424,291.48, up 13.63% on October and 2.79% on November 2025.

### Product ranking

`sql/analysis_queries.sql`

```sql
-- Question: which products make the most and least gross profit (latest 12 months)?
WITH profit AS (
    SELECT p.product_id, p.product_name, p.category,
           COALESCE(SUM(v.revenue), 0) AS revenue, COALESCE(SUM(v.gross_profit), 0) AS gross_profit
    FROM products p
    LEFT JOIN v_sales v ON v.product_id = p.product_id AND v.order_date BETWEEN '2025-12-01' AND '2026-11-30'
    GROUP BY p.product_id
),
ranked AS (
    SELECT *, RANK() OVER (ORDER BY gross_profit DESC) AS best,
           RANK() OVER (ORDER BY gross_profit ASC) AS worst
    FROM profit
)
SELECT CASE WHEN best <= 10 THEN 'Top 10' ELSE 'Bottom 10' END AS list, product_name, category,
       ROUND(revenue, 2) AS revenue, ROUND(gross_profit, 2) AS gross_profit, best AS profit_rank
FROM ranked WHERE best <= 10 OR worst <= 10 ORDER BY profit_rank;
```

**What it does:** Ten best and ten worst products by gross profit.

**Why this way:** LEFT JOIN from products keeps a product with no sales at zero.

**Sample result:** Best: Electronics 091, 62,508.08.

### Regions against target

`sql/analysis_queries.sql`

```sql
-- Question: which regions underperform against target (latest 12 months)?
WITH actual AS (
    SELECT region_id, SUM(revenue) AS revenue, SUM(gross_profit) AS gross_profit
    FROM v_sales WHERE order_date BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY region_id
),
goal AS (
    SELECT region_id, SUM(target_revenue) AS target FROM targets
    WHERE month BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY region_id
),
spend AS (
    SELECT region_id, SUM(spend) AS marketing, SUM(conversions) AS conversions FROM marketing
    WHERE month BETWEEN '2025-12-01' AND '2026-11-30' GROUP BY region_id
)
SELECT r.sales_region, ROUND(a.revenue, 2) AS revenue, ROUND(g.target, 2) AS target,
       ROUND(100 * a.revenue / g.target, 2) AS attainment_pct,
       ROUND(a.gross_profit - s.marketing, 2) AS net_profit,
       ROUND(s.marketing / s.conversions, 2) AS cost_per_conversion,
       CASE WHEN a.revenue >= g.target THEN 'On target'
            WHEN a.revenue >= 0.95 * g.target THEN 'Slightly below' ELSE 'Underperforming' END AS status,
       DENSE_RANK() OVER (ORDER BY a.revenue / g.target DESC) AS attainment_rank
FROM v_region r
INNER JOIN actual a ON a.region_id = r.region_id
INNER JOIN goal g ON g.region_id = r.region_id
INNER JOIN spend s ON s.region_id = r.region_id
ORDER BY attainment_rank;
```

**What it does:** Revenue, target, attainment, net profit and status per region.

**Why this way:** Each source is summed in its own CTE first, so joining cannot multiply rows.

**Sample result:** Northeast 86.14%, Underperforming.

### Retention

`sql/analysis_queries.sql`

```sql
-- Question: what share of one year's customers buy again the next year? (2026 is Jan-Nov)
WITH active AS (SELECT DISTINCT customer_id, CAST(substr(order_date, 1, 4) AS INTEGER) AS year FROM v_sales)
SELECT a.year, COUNT(*) AS customers, COUNT(b.customer_id) AS bought_again_next_year,
       ROUND(100.0 * COUNT(b.customer_id) / COUNT(*), 2) AS retention_pct
FROM active a LEFT JOIN active b ON b.customer_id = a.customer_id AND b.year = a.year + 1
WHERE a.year < 2026 GROUP BY a.year ORDER BY a.year;
```

**What it does:** Share of one year's customers who buy again the next year.

**Why this way:** A LEFT JOIN keeps the customers who did not return.

**Sample result:** 2025 to 2026: 59.61%.

## Python

### Date parsing

`src/cleaning.py`

```python
def parse_dates(values: pd.Series) -> pd.Series:
    """Accept yyyy-mm-dd or dd/mm/yyyy; anything else (or an impossible date) is NaT."""
    text = values.fillna("").astype(str).str.strip()
    iso = pd.to_datetime(text.where(text.str.match(r"^\d{4}-\d{2}-\d{2}$")), format="%Y-%m-%d", errors="coerce")
    dmy = pd.to_datetime(text.where(text.str.match(r"^\d{2}/\d{2}/\d{4}$")), format="%d/%m/%Y", errors="coerce")
    return iso.fillna(dmy)
```

**What it does:** Accepts two formats and rejects impossible dates.

**Why this way:** Explicit formats avoid day and month being swapped silently.

**Sample result:** 90 impossible order dates found.

### Synthetic cleaning

`src/cleaning.py`

```python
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
```

**What it does:** Validates columns, removes duplicates, fixes text and dates, and counts every change.

**Why this way:** The counts become the data-quality report.

**Sample result:** 400 duplicate sales lines removed.

### Segmentation

`src/analytics.py`

```python
def segment_customers(features: pd.DataFrame, seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """K-means on log-scaled, standardised RFM.

    k is the best silhouette among 3..6: two clusters only separate "more" from
    "less" and give marketing nothing to act on.
    """
    matrix = StandardScaler().fit_transform(np.log1p(features[FEATURES]))
    scores = choose_clusters(matrix, seed=seed)
    usable = scores[scores.k.between(3, 6)]
    k = int(usable.loc[usable.silhouette.idxmax(), "k"])
    result = features.copy()
    result["cluster"] = KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(matrix)
    result["cluster_name"] = result.cluster.map(name_clusters(result))
    return result, scores, k
```

**What it does:** Log and standard scaling, then K-means with a chosen k.

**Why this way:** Skewed values would otherwise dominate the distance.

**Sample result:** k = 4, silhouette 0.379.

### Forecast with a test

`src/analytics.py`

```python
def forecast(monthly: pd.Series) -> tuple[pd.DataFrame, dict]:
    """Test on the last 6 months, then forecast the next 3 using all data."""
    train, test = monthly.iloc[:-HOLDOUT], monthly.iloc[-HOLDOUT:]
    model_test, _ = holt_winters(train, HOLDOUT)
    naive_test = seasonal_naive(train, HOLDOUT)
    scores = {"holdout_months": HOLDOUT, "holdout_start": str(test.index[0].date()),
              "mape_holt_winters": mape(test, model_test), "mape_seasonal_naive": mape(test, naive_test)}
    scores["chosen"] = ("holt_winters" if scores["mape_holt_winters"] <= scores["mape_seasonal_naive"]
                        else "seasonal_naive")

    future, fitted = holt_winters(monthly, HORIZON)
    if scores["chosen"] == "seasonal_naive":
        future = seasonal_naive(monthly, HORIZON)
    spread = float(np.std((monthly.to_numpy() - fitted) / fitted))   # typical relative error

    rows = [{"month": m, "actual": v, "forecast": np.nan, "baseline": np.nan} for m, v in train.items()]
    rows += [{"month": m, "actual": v, "forecast": f, "baseline": b}
             for (m, v), f, b in zip(test.items(), model_test, naive_test)]
    ahead = pd.date_range(monthly.index[-1], periods=HORIZON + 1, freq="MS")[1:]
    rows += [{"month": m, "actual": np.nan, "forecast": f, "baseline": b}
             for m, f, b in zip(ahead, future, seasonal_naive(monthly, HORIZON))]
    result = pd.DataFrame(rows)
    is_future = result.actual.isna()
    result["lower"] = np.where(is_future, result.forecast * (1 - 1.96 * spread), np.nan)
    result["upper"] = np.where(is_future, result.forecast * (1 + 1.96 * spread), np.nan)
    result["period_type"] = np.select([is_future, result.forecast.notna()], ["Forecast", "Test"], default="History")
    scores["next_quarter_total"] = float(result[is_future].forecast.sum())
    return result, scores
```

**What it does:** Hides 6 months, compares model and baseline, then forecasts 3 months.

**Why this way:** The error shown is on data the model had not seen.

**Sample result:** 4.9% against 6.0%.

### One command

`src/run_pipeline.py`

```python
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
```

**What it does:** Runs every step in order with logging.

**Why this way:** Folders are parameters so it can be tested.

**Sample result:** Writes the database, CSVs and reports.

## DAX

### Revenue

`dashboard/BusinessPerformance.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure Revenue = SUMX(FILTER(Fact_Sales, Fact_Sales[is_sale]), Fact_Sales[quantity] * Fact_Sales[price] * (1 - Fact_Sales[discount]))
```

**What it does:** Line revenue after discount for sold lines.

**Why this way:** SUMX evaluates the price formula row by row.

**Sample result:** 3,956,360.93 for 2025.

### Previous year, same days

`dashboard/BusinessPerformance.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Revenue PY' =
		VAR LastSale = CALCULATE(MAX(Fact_Sales[order_date]), REMOVEFILTERS())
		VAR Days = FILTER(VALUES(Dim_Date[Date]), Dim_Date[Date] <= LastSale)
		RETURN
		    CALCULATE([Revenue], SAMEPERIODLASTYEAR(Days))
```

**What it does:** Last year's revenue for the days that have happened.

**Why this way:** A part year is not compared with a full year.

**Sample result:** 3,474,287.71 for 2026 to date.

### Retention

`dashboard/BusinessPerformance.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Retention %' =
		VAR BuyersNow = CALCULATETABLE(VALUES(Fact_Sales[customer_id]), Fact_Sales[is_sale] = TRUE())
		VAR BuyersBefore = CALCULATETABLE(CALCULATETABLE(VALUES(Fact_Sales[customer_id]), Fact_Sales[is_sale] = TRUE()), SAMEPERIODLASTYEAR(Dim_Date[Date]))
		RETURN
		    DIVIDE(COUNTROWS(INTERSECT(BuyersBefore, BuyersNow)), COUNTROWS(BuyersBefore))
```

**What it does:** Last year's buyers who bought again.

**Why this way:** CALCULATETABLE builds both customer lists; INTERSECT counts the overlap.

**Sample result:** 61.3% for 2025.

### Product rank

`dashboard/BusinessPerformance.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Product Profit Rank' = IF(HASONEVALUE(Dim_Product[product_name]), RANKX(ALLSELECTED(Dim_Product[product_name], Dim_Product[category]), [Gross Profit], , DESC))
```

**What it does:** Ranks products by gross profit.

**Why this way:** ALL ranks against every product; HASONEVALUE blanks the total.

**Sample result:** Electronics 091 = 1.

### KPI switch

`dashboard/BusinessPerformance.SemanticModel/definition/tables/_Measures.tmdl`

```dax
measure 'Selected KPI' =
		SWITCH(SELECTEDVALUE(KPI_Selector[KPI], "Revenue"),
		    "Revenue", [Revenue],
		    "Gross Profit", [Gross Profit],
		    "Orders", [Orders],
		    "Average Order Value", [Average Order Value])
```

**What it does:** Returns the KPI chosen in the slicer.

**Why this way:** One chart, four questions.

**Sample result:** Revenue is the default.

## Power Query

### Reusable loader

`dashboard/BusinessPerformance.SemanticModel/definition/expressions.tmdl`

```powerquery
(relativePath as text) as table =>
let
    File = File.Contents(DataFolder & "\processed\" & relativePath),
    Parsed = Csv.Document(File, [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    PromotedHeaders = Table.PromoteHeaders(Parsed, [PromoteAllScalars = true]),
    BlanksAsNull = Table.ReplaceValue(PromotedHeaders, "", null, Replacer.ReplaceValue, Table.ColumnNames(PromotedHeaders))
in
    BlanksAsNull
```

**What it does:** Reads a CSV under the data folder and turns blanks into nulls.

**Why this way:** One place to change; the folder is a parameter.

**Sample result:** Used by every CSV query.

### Calendar function

`dashboard/BusinessPerformance.SemanticModel/definition/expressions.tmdl`

```powerquery
(firstDay as date, lastDay as date) as table =>
let
    Days = List.Dates(firstDay, Duration.Days(lastDay - firstDay) + 1, #duration(1, 0, 0, 0)),
    AsTable = Table.FromList(Days, Splitter.SplitByNothing(), {"Date"}),
    AddedYear = Table.AddColumn(AsTable, "Year", each Date.Year([Date])),
    AddedMonthNo = Table.AddColumn(AddedYear, "MonthNo", each Date.Month([Date])),
    AddedMonth = Table.AddColumn(AddedMonthNo, "Month", each Date.ToText([Date], "MMM", "en-US")),
    AddedYearMonth = Table.AddColumn(AddedMonth, "YearMonth", each Date.ToText([Date], "yyyy-MM", "en-US"))
in
    AddedYearMonth
```

**What it does:** Builds a date table between two dates.

**Why this way:** Used for both the synthetic and the real calendar.

**Sample result:** Two date tables.

### Append, merge, conditional column

`dashboard/BusinessPerformance.SemanticModel/definition/tables/Fact_Sales.tmdl`

```powerquery
AppendedYears = Table.Combine(List.Transform(Years, each fnLoadCsv("synthetic\sales_" & Text.From(_) & ".csv"))),
Orders = Table.Buffer(fnLoadCsv("synthetic\orders.csv")),
MergedOrders = Table.NestedJoin(AppendedYears, {"order_id"}, Orders, {"order_id"}, "o", JoinKind.Inner),
ExpandedOrders = Table.ExpandTableColumn(MergedOrders, "o", {"customer_id", "order_date", "delivery_date", "status"}),
Products = Table.Buffer(fnLoadCsv("synthetic\products.csv")),
MergedProducts = Table.NestedJoin(ExpandedOrders, {"product_id"}, Products, {"product_id"}, "p", JoinKind.Inner),
ExpandedProducts = Table.ExpandTableColumn(MergedProducts, "p", {"price", "cost"}),
Customers = Table.Buffer(fnLoadCsv("synthetic\customers.csv")),
MergedCustomers = Table.NestedJoin(ExpandedProducts, {"customer_id"}, Customers, {"customer_id"}, "c", JoinKind.Inner),
ExpandedCustomers = Table.ExpandTableColumn(MergedCustomers, "c", {"region_id"}),
AddedIsSale =
```

**What it does:** Appends yearly files, merges lookups and flags sales.

**Why this way:** Lookups are buffered so the merge is fast.

**Sample result:** One fact table of sales lines.
