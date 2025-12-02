# send_monthly_report.py
"""
Script to generate the latest available GRI PDF report and email it to recipients.
Designed to be run by Windows Task Scheduler once per month (first day 09:00).
"""

from dotenv import load_dotenv
load_dotenv()

import os
import sys
import traceback
from datetime import datetime

# ensure project root is on path if running from scheduler
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.append(ROOT)

from src.report_generator import build_gri_pdf_report, get_available_years_for_reports
from src.email_sender import send_pdf_via_email

# recipients in .env as comma-separated list, or leave empty to send to sender itself
RECIPIENTS = os.getenv("RECIPIENTS", os.getenv("EMAIL_SENDER"))
PDF_PREFIX = os.getenv("PDF_PREFIX", "GRI_Report")

def main():
    try:
        years = get_available_years_for_reports()
        if years:
            selected_year = max(years)
        else:
            selected_year = datetime.now().year

        print(f"[send_monthly_report] Generating report for year: {selected_year}")
        pdf_buffer = build_gri_pdf_report(selected_year)
        pdf_bytes = pdf_buffer.getvalue()
        pdf_name = f"{PDF_PREFIX}_{selected_year}.pdf"

        subject = f"Monthly GRI Report - {selected_year} (generated {datetime.now().date().isoformat()})"
        body = f"Attached is the latest GRI report for year {selected_year}.\nGenerated automatically."

        # send
        send_pdf_via_email(receiver_emails=RECIPIENTS, pdf_bytes=pdf_bytes, pdf_name=pdf_name, subject=subject, body=body)
        print("[send_monthly_report] Email sent successfully to:", RECIPIENTS)
    except Exception as e:
        print("[send_monthly_report] ERROR:", e)
        traceback.print_exc()

if __name__ == "__main__":
    main()
