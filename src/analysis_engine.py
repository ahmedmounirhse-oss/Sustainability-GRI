# src/analysis_engine.py
import pandas as pd
import numpy as np
from io import BytesIO
import calendar
import plotly.express as px
import plotly.graph_objects as go

MONTH_MAP = {m: i for i, m in enumerate(calendar.month_abbr) if m}
# add full names
for i, m in enumerate(calendar.month_name):
    if m:
        MONTH_MAP[m] = i
# lowercase keys
MONTH_MAP = {k.lower(): v for k, v in MONTH_MAP.items()}


def _normalize_month(col):
    # Accept numbers, abbreviations (Jan), full names (January)
    def to_num(x):
        if pd.isna(x):
            return np.nan
        if isinstance(x, (int, float)) and not np.isnan(x):
            return int(x)
        s = str(x).strip()
        s_low = s.lower()
        if s_low in MONTH_MAP:
            return MONTH_MAP[s_low]
        # try parse numeric inside string
        try:
            return int(s)
        except Exception:
            return np.nan
    return col.apply(to_num)


def read_uploaded_file(uploaded_file):
    """
    Accept UploadedFile (streamlit) or path string.
    Returns dict: {sheet_name: df_clean}
    Expects sheets like Energy_Consumption, Water_Usage, Emissions, Waste_Generation,
    but works generically.
    """
    if hasattr(uploaded_file, "read"):
        content = uploaded_file.read()
        try:
            xls = pd.ExcelFile(BytesIO(content))
            sheets = {}
            for s in xls.sheet_names:
                df = xls.parse(s)
                df_clean = clean_df(df)
                sheets[s] = df_clean
            return sheets
        except Exception:
            # try CSV
            try:
                df = pd.read_csv(BytesIO(content))
                return {"sheet1": clean_df(df)}
            except Exception as e:
                raise ValueError(f"Unsupported file format: {e}")
    else:
        # path-like
        path = str(uploaded_file)
        if path.lower().endswith((".xls", ".xlsx")):
            xls = pd.ExcelFile(path)
            sheets = {}
            for s in xls.sheet_names:
                df = xls.parse(s)
                sheets[s] = clean_df(df)
            return sheets
        elif path.lower().endswith(".csv"):
            df = pd.read_csv(path)
            return {"sheet1": clean_df(df)}
        else:
            raise ValueError("Unsupported file path type.")


def clean_df(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    # strip column names
    df.columns = [str(c).strip() for c in df.columns]

    # common mapping
    lower = {c.lower(): c for c in df.columns}
    col_map = {}
    if "year" in lower:
        col_map[lower["year"]] = "Year"
    if "date" in lower:
        col_map[lower["date"]] = "Date"
    if "month" in lower:
        col_map[lower["month"]] = "Month"
    if "value" in lower:
        col_map[lower["value"]] = "Value"
    if "indicator" in lower:
        col_map[lower["indicator"]] = "Indicator"
    if "unit" in lower:
        col_map[lower["unit"]] = "Unit"
    if "remarks" in lower:
        col_map[lower["remarks"]] = "Remarks"

    if col_map:
        df = df.rename(columns=col_map)

    # If Date exists but Year/Month missing, extract
    if "Date" in df.columns and ("Year" not in df.columns or "Month" not in df.columns):
        try:
            df["Date"] = pd.to_datetime(df["Date"])
            df["Year"] = df["Date"].dt.year
            df["Month"] = df["Date"].dt.month
        except Exception:
            pass

    # Normalize Month column to int 1..12
    if "Month" in df.columns:
        df["Month"] = _normalize_month(df["Month"])

    # Ensure Year integer
    if "Year" in df.columns:
        df["Year"] = pd.to_numeric(df["Year"], errors="coerce").astype("Int64")

    # Ensure Value numeric
    if "Value" in df.columns:
        df["Value"] = pd.to_numeric(df["Value"], errors="coerce")

    # Drop rows with missing Value
    if "Value" in df.columns:
        df = df[df["Value"].notna()]

    # Sort
    if "Year" in df.columns and "Month" in df.columns:
        df = df.sort_values(["Year", "Month"])

    df = df.reset_index(drop=True)
    return df


# --------------------------
# Aggregations & comparisons
# --------------------------
def yoy_comparison(df: pd.DataFrame):
    """
    Year-over-Year: returns yearly totals and pct change from previous year.
    """
    if "Year" not in df.columns or "Value" not in df.columns:
        return {}
    yearly = df.groupby("Year")["Value"].sum().sort_index()
    yoY = yearly.pct_change().fillna(0) * 100
    res = pd.DataFrame({
        "Year": yearly.index.astype(int),
        "Total": yearly.values,
        "YoY_pct": yoY.values
    })
    return res


def mom_change(df: pd.DataFrame, year: int = None):
    """
    Month-over-Month % change for a given year (latest by default).
    Returns DataFrame Month, Value, MoM_pct.
    """
    if "Year" not in df.columns or "Month" not in df.columns:
        return pd.DataFrame()
    if year is None:
        year = int(df["Year"].max())
    d = df[df["Year"] == year].sort_values("Month")
    d = d[["Month", "Value"]].copy()
    d["MoM_pct"] = d["Value"].pct_change().fillna(0) * 100
    return d


# --------------------------
# Anomaly detection
# --------------------------
def detect_anomalies(df: pd.DataFrame, z_thresh_year=2.0, z_thresh_global=2.5):
    """
    Sets columns:
      - anomaly_year (1 if outlier within same year by z-score)
      - anomaly_global (1 if outlier comparing same month across years)
    """
    df = df.copy()
    df["anomaly_year"] = 0
    if "Year" in df.columns and "Value" in df.columns:
        for y in df["Year"].dropna().unique():
            sub = df[df["Year"] == y]
            if len(sub) < 3 or sub["Value"].std() == 0:
                continue
            z = (sub["Value"] - sub["Value"].mean()) / sub["Value"].std()
            df.loc[sub.index, "anomaly_year"] = (z.abs() > z_thresh_year).astype(int)

    df["anomaly_global"] = 0
    if "Month" in df.columns and "Value" in df.columns:
        monthly_mean = df.groupby("Month")["Value"].transform("mean")
        monthly_std = df.groupby("Month")["Value"].transform("std").replace(0, np.nan)
        zg = (df["Value"] - monthly_mean) / monthly_std
        df["anomaly_global"] = (zg.abs() > z_thresh_global).fillna(0).astype(int)
    return df


# --------------------------
# Forecasting
# --------------------------
def forecast_next_year_by_month_trend(df: pd.DataFrame, years_ahead=1):
    """
    For each calendar month, fit linear trend over years (if >1 year available)
    Predict value for next year by month. Fallback: monthly average.
    Returns DataFrame Year, Month, Forecast.
    """
    if "Year" not in df.columns or "Month" not in df.columns or "Value" not in df.columns:
        raise ValueError("Data must contain Year, Month, Value")

    last_year = int(df["Year"].max())
    target_year = last_year + years_ahead
    rows = []
    for m in sorted(df["Month"].dropna().unique()):
        sub = df[df["Month"] == m].dropna(subset=["Value", "Year"])
        if len(sub["Year"].unique()) >= 2:
            # simple linear fit: Value ~ Year
            coeffs = np.polyfit(sub["Year"].astype(int), sub["Value"].astype(float), 1)
            pred = np.polyval(coeffs, target_year)
            if np.isfinite(pred):
                rows.append({"Year": target_year, "Month": int(m), "Forecast": float(pred)})
                continue
        # fallback
        mean_val = float(sub["Value"].mean()) if len(sub) > 0 else 0.0
        rows.append({"Year": target_year, "Month": int(m), "Forecast": mean_val})
    return pd.DataFrame(rows)


# --------------------------
# Automatic insights (GRI-aware)
# --------------------------
def generate_insights(df: pd.DataFrame, indicator_name: str = None):
    """
    Returns a short list of insight strings (English), GRI-aware.
    """
    out = []
    try:
        df2 = detect_anomalies(df)
    except Exception:
        df2 = df.copy()

    # Basic stats
    if "Value" in df2.columns:
        overall_mean = df2["Value"].mean()
        overall_max = df2["Value"].max()
        overall_min = df2["Value"].min()
        out.append(f"The indicator shows average value of {overall_mean:.2f}, with max {overall_max:.2f} and min {overall_min:.2f}.")

    # Years
    if "Year" in df2.columns:
        yoy = yoy_comparison(df2)
        if not yoy.empty:
            last = yoy.iloc[-1]
            out.append(f"Year-over-year change to {int(last['Year'])}: {last['YoY_pct']:.1f}% (total {last['Total']:.2f}).")

    # Anomalies summary
    if "anomaly_year" in df2.columns or "anomaly_global" in df2.columns:
        n_year = int(df2["anomaly_year"].sum()) if "anomaly_year" in df2.columns else 0
        n_global = int(df2["anomaly_global"].sum()) if "anomaly_global" in df2.columns else 0
        out.append(f"Detected {n_year} within-year anomalies and {n_global} cross-year anomalies.")

    # GRI-specific hints from indicator_name
    if indicator_name:
        if "302" in indicator_name:
            out.append("This is related to GRI 302 (Energy). Consider energy efficiency measures and reporting scopes (fuel vs electricity).")
        if "303" in indicator_name:
            out.append("This relates to GRI 303 (Water). Check water sources and recycling rates.")
        if "305" in indicator_name:
            out.append("This relates to GRI 305 (Emissions). Ensure correct scope1/scope2 allocation and emission factors.")
        if "306" in indicator_name:
            out.append("This relates to GRI 306 (Waste). Identify hazardous vs non-hazardous waste and recycling improvements.")

    return out


# --------------------------
# Charts (Plotly)
# --------------------------
def plot_multiyear(df: pd.DataFrame, title: str = None):
    fig = px.line(df, x="Month", y="Value", color="Year", markers=True, title=title)
    return fig


def plot_year(df: pd.DataFrame, year: int):
    d = df[df["Year"] == year].sort_values("Month")
    fig = px.line(d, x="Month", y="Value", markers=True, title=f"Trend {year}")
    return fig


def plot_heatmap(df: pd.DataFrame, title: str = "Heatmap"):
    pivot = df.pivot_table(index="Year", columns="Month", values="Value")
    fig = px.imshow(pivot, text_auto=True, aspect="auto", title=title)
    return fig


def plot_forecast_vs_actual(df: pd.DataFrame, forecast_df: pd.DataFrame, year: int):
    # build actual for that year
    actual = df[df["Year"] == year].set_index("Month")["Value"]
    fc = forecast_df.set_index("Month")["Forecast"]
    months = sorted(set(actual.index) | set(fc.index))
    values_actual = [actual.get(m, None) for m in months]
    values_fc = [fc.get(m, None) for m in months]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=months, y=values_actual, mode="lines+markers", name=f"Actual {year}"))
    fig.add_trace(go.Scatter(x=months, y=values_fc, mode="lines+markers", name=f"Forecast"))
    fig.update_layout(title=f"Actual {year} vs Forecast")
    return fig
def build_text_context(df: pd.DataFrame, indicator_name: str = None, n_sample=6):
    """
    Build a compact human-friendly context string from DataFrame for prompt injection.
    """
    parts = []
    if indicator_name:
        parts.append(f"Indicator: {indicator_name}")

    # basic stats
    if "Value" in df.columns:
        mean = df["Value"].mean()
        mn = df["Value"].min()
        mx = df["Value"].max()
        parts.append(f"Summary stats — mean: {mean:.2f}, min: {mn:.2f}, max: {mx:.2f}.")

    # YoY
    try:
        yoy = yoy_comparison(df)
        if not yoy.empty:
            last = yoy.iloc[-1]
            parts.append(f"Latest YoY: year {int(last['Year'])} total {last['Total']:.1f} change {last['YoY_pct']:.1f}%.")
    except Exception:
        pass

    # MoM (latest)
    try:
        mom = mom_change(df)
        if not mom.empty:
            last_rows = mom.tail(3).to_dict('records')
            mom_s = ", ".join([f"M{int(r['Month'])}:{r['Value']:.1f}({r['MoM_pct']:.1f}%)" for r in last_rows])
            parts.append(f"Recent MoM (latest 3): {mom_s}.")
    except Exception:
        pass

    # anomalies
    try:
        df_anom = detect_anomalies(df)
        n_year = int(df_anom.get("anomaly_year", pd.Series(dtype=int)).sum() if "anomaly_year" in df_anom.columns else 0)
        n_global = int(df_anom.get("anomaly_global", pd.Series(dtype=int)).sum() if "anomaly_global" in df_anom.columns else 0)
        parts.append(f"Anomalies detected — within-year: {n_year}, cross-month: {n_global}.")
    except Exception:
        pass

    # sample rows
    try:
        sample = df.sort_values(["Year","Month"]).tail(n_sample)[["Year","Month","Value"]].to_dict('records')
        sample_s = "; ".join([f"{r['Year']}-M{int(r['Month'])}:{r['Value']:.1f}" for r in sample])
        parts.append(f"Recent samples: {sample_s}.")
    except Exception:
        pass

    # forecast summary (avg)
    try:
        fc = forecast_next_year_by_month_trend(df)
        if not fc.empty:
            avg_fc = fc['Forecast'].mean()
            parts.append(f"Forecast next year average monthly ≈ {avg_fc:.1f}.")
    except Exception:
        pass

    context = " ".join(parts)
    # keep it reasonably short
    if len(context) > 2200:
        context = context[:2200] + " ..."
    return context
