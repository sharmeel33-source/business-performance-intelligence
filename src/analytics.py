"""Customer segmentation (K-means) and revenue forecasting (Holt-Winters)."""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler
from statsmodels.tsa.holtwinters import ExponentialSmoothing

log = logging.getLogger("analytics")
FEATURES = ["recency_days", "frequency", "monetary"]
HOLDOUT = 6
HORIZON = 3


def customer_features(lines: pd.DataFrame, as_of: pd.Timestamp) -> pd.DataFrame:
    """Recency, frequency and monetary value per customer from valid sales lines."""
    result = lines.groupby("customer_id", as_index=False).agg(
        last=("order_date", "max"), frequency=("order_id", "nunique"), monetary=("revenue", "sum"))
    result["recency_days"] = (as_of - result["last"]).dt.days
    return result.drop(columns="last")


def choose_clusters(matrix: np.ndarray, k_values: range = range(2, 9), seed: int = 0) -> pd.DataFrame:
    """Inertia and silhouette score for each candidate cluster count."""
    rows = []
    for k in k_values:
        model = KMeans(n_clusters=k, n_init=10, random_state=seed).fit(matrix)
        rows.append({"k": k, "inertia": model.inertia_,
                     "silhouette": silhouette_score(matrix, model.labels_, sample_size=3000, random_state=seed)})
    return pd.DataFrame(rows)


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


def name_clusters(result: pd.DataFrame) -> dict:
    """Name each cluster from its own profile: spend level and how recently it bought."""
    profile = result.groupby("cluster")[["recency_days", "monetary"]].median()
    typical = result.monetary.median()
    names: dict = {}
    for cluster, row in profile.sort_values("monetary", ascending=False).iterrows():
        spend = "high spend" if row.monetary >= typical else "low spend"
        state = "Active" if row.recency_days <= 90 else "Lapsed"
        name = f"{state}, {spend}"
        while name in names.values():
            name += " (smaller)"
        names[cluster] = name
    return names


def mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    """Mean absolute percentage error, as a fraction. Zero actuals are skipped."""
    actual, predicted = np.asarray(actual, float), np.asarray(predicted, float)
    keep = actual != 0
    if not keep.any():
        return float("nan")
    return float(np.mean(np.abs(actual[keep] - predicted[keep]) / np.abs(actual[keep])))


def seasonal_naive(series: pd.Series, horizon: int) -> np.ndarray:
    """Baseline: the same month one year earlier."""
    if len(series) < 12:
        raise ValueError("Need at least 12 months for a seasonal baseline")
    return np.array([series.iloc[len(series) - 12 + (i % 12)] for i in range(horizon)])


def holt_winters(series: pd.Series, horizon: int) -> tuple[np.ndarray, np.ndarray]:
    """Additive trend, multiplicative season. Returns (forecast, in-sample fit)."""
    if len(series) < 24:
        raise ValueError("Holt-Winters with yearly season needs at least 24 months")
    model = ExponentialSmoothing(series, trend="add", seasonal="mul", seasonal_periods=12,
                                 initialization_method="estimated").fit()
    return np.asarray(model.forecast(horizon)), np.asarray(model.fittedvalues)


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
