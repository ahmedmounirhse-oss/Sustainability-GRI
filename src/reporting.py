# src/reporting.py
from typing import Optional
import pandas as pd

def build_indicator_narrative(indicator_key: str, df: pd.DataFrame, year: int, unit_label: Optional[str] = "") -> str:
    """
    Build a short professional narrative for an indicator for the given year.
    Uses yearly aggregation if available.
    """
    try:
        if df is None or df.empty:
            return "No data available for this indicator."

        # ensure Value numeric
        df = df.copy()
        if "Value" in df.columns:
            df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
        # compute yearly totals
        if "Year" in df.columns:
            yearly = df.groupby("Year", as_index=False)["Value"].sum().rename(columns={"Value": "total"})
            if year in yearly["Year"].values:
                r = yearly[yearly["Year"] == year].iloc[0]
                total = r["total"]
                # compare to prev year if exists
                prev = yearly[yearly["Year"] == (year - 1)]
                if not prev.empty:
                    prev_total = prev.iloc[0]["total"]
                    change_pct = ((total - prev_total) / prev_total) * 100 if prev_total != 0 else None
                    if change_pct is None or pd.isna(change_pct):
                        trend = "stable compared to last year."
                    elif change_pct > 0:
                        trend = f"increased by {change_pct:.1f}% compared to last year."
                    else:
                        trend = f"decreased by {abs(change_pct):.1f}% compared to last year."
                else:
                    trend = "no prior year for comparison."
                narrative = (
                    f"In {year}, the reported total for this indicator was {total:,.2f} {unit_label}. "
                    f"The indicator {trend} This reflects operational performance and changes in activity levels."
                )
                return narrative
        # fallback
        return "Not enough data to produce a detailed narrative."
    except Exception as e:
        return f"Error building narrative: {str(e)}"
