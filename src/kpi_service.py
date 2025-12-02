"""
src/kpi_service.py

KPI utilities used by the Streamlit app. This file provides a set of
robust helper functions that work with the project data layout:
expected columns: Year, Month, Value, Unit (but functions are defensive
against small variations in column names).

Functions provided (public API):
- normalize_columns(df)
- compute_monthly_totals(df)
- compute_yearly_totals(df)
- yoy_comparison(df)
- mom_change(df)
- detect_anomalies(df)
- detect_year_anomalies(df)
- forecast_next_year_by_month_trend(df)
- forecast_next_year(yearly_df)

The implementations aim to be simple, transparent and reliable for a
reporting dashboard (no heavy ML dependencies).
"""

from typing import Tuple
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression


def _ensure_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        raise ValueError("Input must be a pandas DataFrame")
    return df.copy()


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize common column names to: Year, Month, Value, Unit

    This looks for close matches and renames columns accordingly.
    """
    df = _ensure_dataframe(df)
    cols = {c.lower(): c for c in df.columns}

    mapping = {}
    # Year
    for candidate in ("year", "Year", "YEAR"):
        if candidate.lower() in cols:
            mapping[cols[candidate.lower()]] = "Year"
            break
    # Month
    for candidate in ("month", "Month", "MONTH"):
        if candidate.lower() in cols:
            mapping[cols[candidate.lower()]] = "Month"
            break
    # Value
    for candidate in ("value", "Value", "val", "amount", "Total"):
        if candidate.lower() in cols:
            mapping[cols[candidate.lower()]] = "Value"
            break
    # Unit
    for candidate in ("unit", "Unit"):
        if candidate.lower() in cols:
            mapping[cols[candidate.lower()]] = "Unit"
            break

    if mapping:
        df = df.rename(columns=mapping)

    # Try to coerce types
    if "Year" in df.columns:
        try:
            df["Year"] = df["Year"].astype(int)
        except Exception:
            pass

    if "Month" in df.columns:
        # try to convert month names to numbers if necessary
        if df["Month"].dtype == object:
            month_map = {
                'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'may': 5, 'jun': 6,
                'jul': 7, 'aug': 8, 'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
            }
            def _to_month(x):
                try:
                    s = str(x).strip()
                    if not s:
                        return np.nan
                    s_low = s.lower()[:3]
                    if s_low in month_map:
                        return month_map[s_low]
                    return int(float(s))
                except Exception:
                    return np.nan
            df["Month"] = df["Month"].apply(_to_month)

    if "Value" in df.columns:
        df["Value"] = pd.to_numeric(df["Value"], errors="coerce")

    return df


def compute_monthly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate values by Year and Month. Returns Year, Month, Value."""
    df = normalize_columns(df)
    if "Year" not in df.columns or "Month" not in df.columns or "Value" not in df.columns:
        raise KeyError("Data must contain Year, Month and Value columns after normalization")

    monthly = (
        df.groupby(["Year", "Month"], as_index=False)["Value"].sum()
        .sort_values(["Year", "Month"]) 
        .reset_index(drop=True)
    )
    return monthly


def compute_yearly_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate yearly totals and compute year-over-year change columns.

    Returns DataFrame with columns: Year, total_value, change_abs, change_pct
    """
    df = normalize_columns(df)

    if "Year" not in df.columns or "Value" not in df.columns:
        raise KeyError("Data must contain Year and Value columns after normalization")

    yearly = df.groupby("Year", as_index=False)["Value"].sum().rename(columns={"Value": "total_value"})
    yearly = yearly.sort_values("Year").reset_index(drop=True)

    yearly["change_abs"] = yearly["total_value"].diff()
    yearly["change_pct"] = yearly["total_value"].pct_change() * 100

    return yearly


def yoy_comparison(df: pd.DataFrame) -> pd.DataFrame:
    """Return Year and YoY% based on yearly totals."""
    yearly = compute_yearly_totals(df)
    out = yearly.rename(columns={"total_value": "Total"})[["Year", "Total", "change_pct"]]
    out = out.rename(columns={"change_pct": "YoY_pct"})
    return out


def mom_change(df: pd.DataFrame) -> pd.DataFrame:
    """Compute month-over-month percentage change on the monthly series.

    Returns DataFrame with columns: Year, Month, Value, MoM_pct
    """
    monthly = compute_monthly_totals(df)
    monthly = monthly.sort_values(["Year", "Month"]).reset_index(drop=True)

    monthly["MoM_pct"] = monthly["Value"].pct_change() * 100
    return monthly


def detect_anomalies(df: pd.DataFrame, z_thresh: float = 3.0) -> pd.DataFrame:
    """Simple anomaly detector using z-score on monthly values.

    Returns rows flagged as anomalies with an 'anomaly' boolean column.
    """
    monthly = compute_monthly_totals(df)
    # compute zscore by month across years
    monthly["_month_mean"] = monthly.groupby("Month")["Value"].transform("mean")
    monthly["_month_std"] = monthly.groupby("Month")["Value"].transform("std").replace(0, np.nan)
    monthly["zscore"] = (monthly["Value"] - monthly["_month_mean"]) / monthly["_month_std"]

    monthly["anomaly"] = monthly["zscore"].abs() > z_thresh
    anomalies = monthly[monthly["anomaly"]].copy()
    # drop helper cols
    anomalies = anomalies.drop(columns=[c for c in anomalies.columns if c.startswith("_")])
    return anomalies


def detect_year_anomalies(df: pd.DataFrame, thresh_pct: float = 50.0) -> pd.DataFrame:
    """Detect years with unusually large change vs previous year (simple rule).

    Returns subset of yearly totals where abs(change_pct) >= thresh_pct.
    """
    yearly = compute_yearly_totals(df)
    flagged = yearly[yearly["change_pct"].abs() >= thresh_pct].copy()
    return flagged


def forecast_next_year_by_month_trend(df: pd.DataFrame) -> pd.DataFrame:
    """Forecast next year month-by-month using linear trend per month.

    Approach:
    - Build monthly time series (Year, Month) -> Value
    - For each month (1..12) fit linear regression of Year vs Value
      and predict for next_year = max(Year)+1
    - If insufficient data, fallback to last-year same-month value

    Returns DataFrame with columns: Month, Forecast
    """
    monthly = compute_monthly_totals(df)
    if monthly.empty:
        return pd.DataFrame()

    last_year = int(monthly["Year"].max())
    next_year = last_year + 1

    results = []
    for m in range(1, 13):
        sub = monthly[monthly["Month"] == m]
        if len(sub) >= 2:
            X = sub[["Year"]].values.reshape(-1, 1)
            y = sub["Value"].values
            model = LinearRegression()
            model.fit(X, y)
            pred = model.predict([[next_year]])[0]
            results.append({"Month": m, "Forecast": float(max(pred, 0.0))})
        else:
            # fallback: use last known value for that month
            last_val = sub[sub["Year"] == last_year]["Value"]
            if not last_val.empty:
                results.append({"Month": m, "Forecast": float(max(last_val.iloc[0], 0.0))})
            else:
                results.append({"Month": m, "Forecast": 0.0})

    return pd.DataFrame(results)


def forecast_next_year(yearly_df: pd.DataFrame) -> Tuple[int, float]:
    """Simple forecast of next-year total based on linear regression on yearly totals.

    Returns (next_year, predicted_total)
    """
    yearly = _ensure_dataframe(yearly_df) if isinstance(yearly_df, pd.DataFrame) and "Year" in yearly_df.columns else None
    if yearly is None:
        # If caller passed raw df with Value/Year
        raise ValueError("forecast_next_year expects a yearly dataframe with columns Year and total_value or raw df")

    # prefer column 'total_value' else try 'Value' aggregation
    if "total_value" not in yearly.columns:
        if "Value" in yearly.columns:
            yearly = yearly.groupby('Year', as_index=False)['Value'].sum().rename(columns={'Value': 'total_value'})
        else:
            raise KeyError("yearly_df must contain 'total_value' or raw 'Value' to aggregate")

    X = yearly[["Year"]].values.reshape(-1, 1)
    y = yearly["total_value"].values
    if len(X) < 2:
        # Not enough points - fallback to last value
        last_year = int(yearly["Year"].max())
        return last_year + 1, float(yearly["total_value"].iloc[-1])

    model = LinearRegression()
    model.fit(X, y)
    next_year = int(yearly["Year"].max()) + 1
    pred = model.predict([[next_year]])[0]
    return next_year, float(max(pred, 0.0))
