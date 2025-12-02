# pages/02_KPI_Dashboard.py
# KPI Dashboard — Comprehensive (Gauges, Radar, KPI Cards, Stats)
#
# Requirements:
# - src.kpi_service provides: normalize_columns, compute_monthly_totals, compute_yearly_totals,
#   yoy_comparison, mom_change, detect_anomalies, forecast_next_year_by_month_trend, forecast_next_year
# - src.data_loader provides: load_indicator
# - plotly installed (plotly.express and plotly.graph_objects)
# - streamlit installed

import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import math
import sys, os

# ensure project root on path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.append(ROOT)

from src.data_loader import load_indicator
from src.config import INDICATORS
from src.kpi_service import (
    normalize_columns,
    compute_monthly_totals,
    compute_yearly_totals,
    yoy_comparison,
    mom_change,
    detect_anomalies,
    forecast_next_year_by_month_trend,
    forecast_next_year,
)

st.set_page_config(page_title="KPI Dashboard — Ultra", page_icon="📊", layout="wide")
st.title("📊 KPI Dashboard — Ultra (Gauges, Radar, KPI Cards)")

# -------------------------
# Sidebar: choose indicator & options
# -------------------------
st.sidebar.header("Settings")
indicator_key = st.sidebar.selectbox("Select Indicator", list(INDICATORS.keys()))
indicator_meta = INDICATORS[indicator_key]

st.sidebar.markdown(f"**Name:** {indicator_meta.kpi_name}")
st.sidebar.markdown(f"**GRI:** {indicator_meta.gri_code}")

# thresholds for coloring (user-configurable)
st.sidebar.markdown("---")
st.sidebar.markdown("**Display thresholds (for Gauge / Cards)**")
g_threshold_good = st.sidebar.number_input("Good threshold (<=)", value=0.0, step=0.1, format="%.1f")
g_threshold_warn = st.sidebar.number_input("Warn threshold (<=)", value=10.0, step=0.1, format="%.1f")
# Interpretation: YoY% gauge: <= good => green, <= warn => orange, else red

st.sidebar.markdown("---")
show_radar = st.sidebar.checkbox("Show Radar Chart (multi-year comparison)", value=True)
show_gauges = st.sidebar.checkbox("Show Gauges", value=True)
show_cards = st.sidebar.checkbox("Show KPI Cards", value=True)

# -------------------------
# Load data
# -------------------------
try:
    df_raw = load_indicator(indicator_key)
except Exception as e:
    st.error(f"Failed to load indicator data: {e}")
    st.stop()

if df_raw is None or df_raw.empty:
    st.error("No data available for this indicator.")
    st.stop()

# normalize names and types
df = normalize_columns(df_raw)

# defensive: require Year and Value
if "Year" not in df.columns or "Value" not in df.columns:
    st.error("Dataset must contain 'Year' and 'Value' columns (or equivalent).")
    st.stop()

# derive utils
unit = df["Unit"].iloc[0] if "Unit" in df.columns else ""
years_available = sorted(df["Year"].dropna().unique().astype(int).tolist())
latest_year = int(max(years_available)) if years_available else None

# compute aggregates and analyses
try:
    yearly = compute_yearly_totals(df)  # Year, total_value, change_abs, change_pct
except Exception as e:
    st.error(f"Error computing yearly totals: {e}")
    st.stop()

try:
    monthly = compute_monthly_totals(df)
except Exception:
    monthly = pd.DataFrame()

try:
    yoy = yoy_comparison(df)
except Exception:
    yoy = pd.DataFrame()

try:
    mom = mom_change(df)
except Exception:
    mom = pd.DataFrame()

try:
    anomalies = detect_anomalies(df)
except Exception:
    anomalies = pd.DataFrame()

try:
    forecast_df = forecast_next_year_by_month_trend(df)
except Exception:
    forecast_df = pd.DataFrame()

# -------------------------
# Helper functions
# -------------------------
def colored_card_html(title: str, value: str, delta: str = None, color: str = "#2E86AB"):
    # small HTML card; Streamlit supports limited HTML via st.markdown(unsafe_allow_html=True)
    delta_html = f"<div style='font-size:12px;color:#333;margin-top:6px'>{delta}</div>" if delta else ""
    html = f"""
    <div style="background:{color};padding:14px;border-radius:10px;color:white;box-shadow:0 4px 8px rgba(0,0,0,0.08);">
        <div style='font-size:12px;opacity:0.95'>{title}</div>
        <div style='font-size:20px;font-weight:700;margin-top:6px'>{value}</div>
        {delta_html}
    </div>
    """
    return html

def stat_min_max_median_mode(series: pd.Series):
    vals = series.dropna().astype(float)
    if vals.empty:
        return (None, None, None, None)
    mn = float(vals.min())
    mx = float(vals.max())
    med = float(vals.median())
    try:
        mode = float(vals.mode().iloc[0])
    except Exception:
        mode = med
    return mn, mx, med, mode

def gauge_color_for_pct(pct: float):
    if pct <= g_threshold_good:
        return "green"
    if pct <= g_threshold_warn:
        return "orange"
    return "red"

# -------------------------
# Top KPIs row (cards)
# -------------------------
if show_cards:
    st.subheader("Key KPIs")
    cols = st.columns([1.2,1,1,1,1])
    # Total latest year
    try:
        r_latest = yearly[yearly["Year"] == latest_year].iloc[0]
        total_latest = r_latest["total_value"]
        yoy_pct_latest = r_latest.get("change_pct", np.nan)
    except Exception:
        total_latest = np.nan
        yoy_pct_latest = np.nan

    # stats across whole series
    mn, mx, med, modev = stat_min_max_median_mode(df["Value"])

    # build cards
    colors = ["#0b6e4f","#ff7f50","#2E86AB","#6f42c1","#d35400"]  # palette
    cols[0].markdown(colored_card_html(f"Total ({latest_year})", f"{total_latest:,.2f} {unit}", f"YoY: {yoy_pct_latest:.1f}%"
                                     if not (pd.isna(yoy_pct_latest)) else None, color=colors[0]), unsafe_allow_html=True)
    cols[1].markdown(colored_card_html("Min", f"{mn:,.2f} {unit}" if mn is not None else "N/A", color=colors[1]), unsafe_allow_html=True)
    cols[2].markdown(colored_card_html("Max", f"{mx:,.2f} {unit}" if mx is not None else "N/A", color=colors[2]), unsafe_allow_html=True)
    cols[3].markdown(colored_card_html("Median", f"{med:,.2f} {unit}" if med is not None else "N/A", color=colors[3]), unsafe_allow_html=True)
    cols[4].markdown(colored_card_html("Mode", f"{modev:,.2f} {unit}" if modev is not None else "N/A", color=colors[4]), unsafe_allow_html=True)

# -------------------------
# Gauges section
# -------------------------
if show_gauges:
    st.markdown("---")
    st.subheader("Gauges")
    gcol1, gcol2 = st.columns([1.5,1])

    # Gauge: choose year to show gauge for its total (one gauge per selected year)
    sel_year_for_gauge = gcol1.selectbox("Choose year for Year-Gauge", years_available, index=max(0, len(years_available)-1))
    # find total for that year
    try:
        yrow = yearly[yearly["Year"] == int(sel_year_for_gauge)].iloc[0]
        y_total = float(yrow["total_value"])
    except Exception:
        y_total = 0.0

    # compute min/max range for gauge scale
    hist_min = float(yearly["total_value"].min()) if not yearly.empty else 0.0
    hist_max = float(yearly["total_value"].max()) if not yearly.empty else y_total if y_total>0 else 1.0
    gauge_domain_max = max(hist_max, y_total) * 1.2

    # Gauge: Year total
    gauge_fig = go.Figure(go.Indicator(
        mode = "gauge+number+delta",
        value = y_total,
        number = {'valueformat':',.2f', 'suffix': f" {unit}"},
        delta = {'reference': yearly[yearly["Year"] == sel_year_for_gauge]["total_value"].shift(1).fillna(y_total).iloc[0] if sel_year_for_gauge in years_available else 0.0,
                 'relative': False, 'valueformat':',.2f'},
        gauge = {
            'axis': {'range': [0, gauge_domain_max]},
            'bar': {'color': "#2E86AB"},
            'steps': [
                {'range':[0, gauge_domain_max*0.6], 'color':'#dfeff6'},
                {'range':[gauge_domain_max*0.6, gauge_domain_max*0.9], 'color':'#bcdff6'},
                {'range':[gauge_domain_max*0.9, gauge_domain_max], 'color':'#99cff6'},
            ],
            'threshold': {
                'line': {'color': "red", 'width': 4},
                'thickness': 0.75,
                'value': gauge_domain_max*0.95
            }
        },
        title = {'text': f"Total — {sel_year_for_gauge}"}
    ))
    gauge_fig.update_layout(height=350, margin=dict(l=10,r=10,t=40,b=10))
    gcol1.plotly_chart(gauge_fig, use_container_width=True)

    # Gauge: YoY %
    try:
        yoy_value = float(yearly[yearly["Year"]==sel_year_for_gauge]["change_pct"].iloc[0])
    except Exception:
        # fallback: compute YoY from yoy dataframe
        try:
            yoy_value = float(yoy[yoy["Year"]==sel_year_for_gauge]["YoY_pct"].iloc[0])
        except Exception:
            yoy_value = 0.0

    # determine color
    color_map = gauge_color_for_pct(yoy_value)
    color_hex = {"green":"#27AE60","orange":"#F39C12","red":"#C0392B"}.get(color_map, "#27AE60")

    yoy_fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value = yoy_value,
        number = {'suffix': '%', 'valueformat':'.1f'},
        gauge={
            'axis': {'range': [-100, 200]},  # allow negative and large increases
            'bar': {'color': color_hex},
            'steps': [
                {'range':[-100, g_threshold_good], 'color':'#e8f8f0'},
                {'range':[g_threshold_good, g_threshold_warn], 'color':'#fff2e0'},
                {'range':[g_threshold_warn, 200], 'color':'#fdecea'},
            ],
            'threshold': {
                'line': {'color': color_hex, 'width': 6},
                'thickness': 0.75,
                'value': yoy_value
            }
        },
        title={'text': f"YoY % — {sel_year_for_gauge}"}
    ))
    yoy_fig.update_layout(height=350, margin=dict(l=10,r=10,t=40,b=10))
    gcol2.plotly_chart(yoy_fig, use_container_width=True)

# -------------------------
# Radar chart (multi-year)
# -------------------------
if show_radar:
    st.markdown("---")
    st.subheader("Radar: Multi-year Monthly Profile Comparison")

    # prepare radar: for each selected year, get monthly series (1..12)
    radar_years = st.multiselect("Select years to compare (Radar)", years_available, default=years_available[-3:] if len(years_available)>=3 else years_available)

    if radar_years:
        radar_df = compute_monthly_totals(df)
        # pivot to months on radial axis
        pivot = radar_df.pivot_table(index="Month", columns="Year", values="Value", aggfunc='sum').fillna(0)
        months = list(range(1,13))
        fig_radar = go.Figure()
        for y in radar_years:
            if y in pivot.columns:
                vals = [pivot.loc[m,y] if m in pivot.index else 0 for m in months]
            else:
                vals = [0]*12
            fig_radar.add_trace(go.Scatterpolar(r=vals, theta=[str(m) for m in months], fill='toself', name=str(y)))
        fig_radar.update_layout(polar=dict(radialaxis=dict(visible=True)), showlegend=True, height=500)
        st.plotly_chart(fig_radar, use_container_width=True)
    else:
        st.info("Choose at least one year for the radar.")

# -------------------------
# Charts & Tables area
# -------------------------
st.markdown("---")
st.subheader("Trends & Tables")

c1, c2 = st.columns([2,1])

with c1:
    st.markdown("**Yearly trend**")
    fig = px.line(yearly, x="Year", y="total_value", markers=True, title=f"{indicator_meta.kpi_name} — Yearly Total")
    fig.update_yaxes(title_text=f"Total ({unit})")
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("**Monthly (latest year)**")
    if not monthly.empty and latest_year is not None:
        df_latest = monthly[monthly["Year"]==latest_year].sort_values("Month")
        fig_m = px.bar(df_latest, x="Month", y="Value", title=f"Monthly Values — {latest_year}")
        st.plotly_chart(fig_m, use_container_width=True)
    else:
        st.info("Monthly data not available for plotting.")

with c2:
    st.markdown("**Statistics**")
    st.write(f"- Data rows: {len(df)}")
    st.write(f"- Years available: {', '.join([str(y) for y in years_available])}")
    st.write(f"- Unit: {unit if unit else '—'}")
    st.markdown("**Anomalies (sample)**")
    if anomalies is None or anomalies.empty:
        st.success("No anomalies detected")
    else:
        st.dataframe(anomalies.head(10))

# -------------------------
# Forecast / Download
# -------------------------
st.markdown("---")
st.subheader("Forecast & Export")

if not forecast_df.empty:
    st.markdown("**Forecast next year (monthly)**")
    st.dataframe(forecast_df.head(12))
    fig_fc2 = px.line(forecast_df, x="Month", y="Forecast", title="Forecast (next year, monthly)", markers=True)
    st.plotly_chart(fig_fc2, use_container_width=True)
else:
    st.info("No forecast available (insufficient data).")

# Export yearly csv
csv = yearly.to_csv(index=False).encode('utf-8')
st.download_button("Download Yearly CSV", data=csv, file_name=f"{indicator_key}_yearly.csv", mime="text/csv")

# -------------------------
# Footer / tips
# -------------------------
st.markdown("---")
st.caption("Features: Gauges per year, YoY gauge with dynamic color thresholds, Radar chart, KPI Cards (Min/Max/Median/Mode). Adjust thresholds in sidebar.")

