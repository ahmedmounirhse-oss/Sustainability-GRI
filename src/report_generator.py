# src/report_generator.py
from io import BytesIO
from typing import List
import pandas as pd
import matplotlib.pyplot as plt

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, Image
)

from .config import INDICATORS
from .data_loader import load_indicator
from .kpi_service import compute_yearly_totals, forecast_next_year
from .reporting import build_indicator_narrative

LOCAL_LOGO_PATH = "assets/company_logo.png"


def _plot_yearly_trend(yearly_df, title: str, unit: str) -> BytesIO:
    buf = BytesIO()
    # Accept both column name styles: 'total_value' or 'total'
    if "total_value" in yearly_df.columns:
        vals = yearly_df["total_value"]
    elif "total" in yearly_df.columns:
        vals = yearly_df["total"]
    else:
        vals = pd.Series([0])

    years = yearly_df["Year"].astype(int)
    plt.figure(figsize=(6, 2.4), dpi=140)
    plt.plot(years, vals, marker="o", linewidth=1.5)
    plt.title(title, fontsize=10)
    plt.ylabel(unit, fontsize=8)
    plt.grid(axis="y", linestyle="--", alpha=0.6)
    plt.tight_layout()
    plt.savefig(buf, format="png", bbox_inches="tight")
    plt.close()
    buf.seek(0)
    return buf


def _format_num(x):
    try:
        return f"{x:,.2f}"
    except Exception:
        return str(x)


def _build_outlook_text(predicted_value: float, unit: str, next_year: int) -> str:
    return (
        f"The projected performance for {next_year} is estimated at "
        f"{_format_num(predicted_value)} {unit}. "
        "This outlook reflects current operational patterns and historical trends."
    )


def build_gri_pdf_report(year: int) -> BytesIO:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=1.7 * cm,
        bottomMargin=1.5 * cm,
        title=f"Sustainability GRI Report {year}",
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="CenterTitle", parent=styles["Title"], alignment=1))
    styles.add(ParagraphStyle(name="SectionHeader", parent=styles["Heading2"], spaceAfter=10))
    styles.add(ParagraphStyle(name="NormalSmall", parent=styles["Normal"], fontSize=9))
    story = []

    # cover
    try:
        logo = Image(LOCAL_LOGO_PATH, width=6 * cm, height=6 * cm)
        logo.hAlign = "CENTER"
        story.append(logo)
    except Exception:
        pass
    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph("Sustainability GRI Report", styles["CenterTitle"]))
    story.append(Paragraph(f"Reporting Year: {year}", styles["Heading3"]))
    story.append(PageBreak())

    # executive summary
    story.append(Paragraph("Executive Summary", styles["SectionHeader"]))
    exec_lines = []
    for key, meta in INDICATORS.items():
        df = load_indicator(key)
        yearly = compute_yearly_totals(df)
        row = yearly[yearly["Year"] == year]
        if row.empty:
            exec_lines.append(f"- {meta.kpi_name}: No data for {year}.")
            continue
        r = row.iloc[0]
        # support both column names
        total = r.get("total_value", None)
        if total is None and "total" in r.index:
            total = r["total"]
        pct = r.get("change_pct", None)
        if pd.isna(pct):
            trend_word = "stable performance"
        elif pct > 0:
            trend_word = f"increased by {pct:.1f}%"
        else:
            trend_word = f"decreased by {abs(pct):.1f}%"
        unit = df["Unit"].iloc[0] if "Unit" in df.columns else ""
        exec_lines.append(f"- {meta.kpi_name} ({meta.gri_code}): {_format_num(total)} {unit} ({trend_word}).")
    story.append(Paragraph("<br/>".join(exec_lines), styles["NormalSmall"]))
    story.append(PageBreak())

    # indicator sections
    for key, meta in INDICATORS.items():
        df = load_indicator(key)
        yearly = compute_yearly_totals(df)
        row = yearly[yearly["Year"] == year]
        story.append(Paragraph(meta.kpi_name, styles["SectionHeader"]))
        story.append(Paragraph(f"GRI Reference: {meta.gri_code}", styles["Normal"]))
        story.append(Spacer(1, 0.3 * cm))
        if row.empty:
            story.append(Paragraph("No data available.", styles["Normal"]))
            story.append(PageBreak())
            continue
        r = row.iloc[0]
        total = r.get("total_value", r.get("total", 0))
        unit = df["Unit"].iloc[0] if "Unit" in df.columns else ""
        kpi_data = [
            ["Metric", "Value"],
            ["Total", f"{_format_num(total)} {unit}"],
            ["YoY Change", "n/a" if pd.isna(r.get('change_abs')) else f"{_format_num(r.get('change_abs'))} {unit}"],
            ["YoY % Change", "n/a" if pd.isna(r.get('change_pct')) else f"{r.get('change_pct'):.1f}%"],
        ]
        table = Table(kpi_data, colWidths=[6 * cm, 8 * cm])
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#003366")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey)
        ]))
        story.append(table)
        story.append(Spacer(1, 0.3 * cm))
        chart = _plot_yearly_trend(yearly, meta.kpi_name, unit)
        story.append(Image(chart, width=15 * cm, height=4 * cm))
        story.append(Spacer(1, 0.3 * cm))
        narrative = build_indicator_narrative(key, df, year, unit_label=unit)
        story.append(Paragraph("<b>Narrative</b>", styles["Normal"]))
        story.append(Paragraph(narrative, styles["NormalSmall"]))
        story.append(Spacer(1, 0.4 * cm))
        next_year, prediction = forecast_next_year(yearly)
        outlook = _build_outlook_text(prediction, unit, next_year)
        story.append(Paragraph("<b>Outlook</b>", styles["Normal"]))
        story.append(Paragraph(outlook, styles["NormalSmall"]))
        story.append(Spacer(1, 0.5 * cm))
        monthly = df[df["Year"] == year].copy()
        if not monthly.empty:
            # normalize month values to numbers when possible
            try:
                month_map = {
                    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
                    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12
                }
                monthly["Month"] = (monthly["Month"].astype(str).str.strip().str.lower()
                                    .apply(lambda x: month_map[x] if x in month_map else int(x)))
            except Exception:
                # leave as is
                pass
            monthly = monthly.sort_values("Month")
            mon_data = [["Month", "Value", "Unit"]]
            for _, row_m in monthly.iterrows():
                mon_data.append([str(row_m.get("Month", "")), _format_num(row_m.get("Value", "")), unit])
            mon_table = Table(mon_data, colWidths=[3 * cm, 4 * cm, 3 * cm])
            mon_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e0e0")),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey)
            ]))
            story.append(Paragraph("<b>Monthly Data</b>", styles["Normal"]))
            story.append(mon_table)
            story.append(Spacer(1, 0.5 * cm))
        story.append(PageBreak())

    # appendix
    story.append(Paragraph("Appendix — Annual Raw Data", styles["SectionHeader"]))
    for key, meta in INDICATORS.items():
        df = load_indicator(key)
        yearly = compute_yearly_totals(df)
        story.append(Paragraph(meta.kpi_name, styles["Heading4"]))
        table_data = [["Year", "Total", "Unit"]]
        for _, r in yearly.iterrows():
            total_val = r.get("total_value", r.get("total", 0))
            table_data.append([int(r["Year"]), _format_num(total_val), df["Unit"].iloc[0] if "Unit" in df.columns else ""])
        table = Table(table_data, colWidths=[3 * cm, 5 * cm, 3 * cm])
        table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.grey)]))
        story.append(table)
        story.append(Spacer(1, 0.5 * cm))

    doc.build(story)
    buffer.seek(0)
    return buffer


def get_available_years_for_reports() -> List[int]:
    years = set()
    for key in INDICATORS.keys():
        df = load_indicator(key)
        if "Year" in df.columns:
            years.update(df["Year"].dropna().astype(int).tolist())
    return sorted(list(years))
