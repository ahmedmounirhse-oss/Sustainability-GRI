import sys, os
from datetime import datetime
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.report_generator import build_gri_pdf_report
from src.email_sender import send_pdf_via_email
from src.data_loader import load_indicator
from src.config import INDICATORS

# =============================
# SETTINGS
# =============================
REPORT_YEAR = datetime.now().year  # يبعت آخر سنة موجودة في الملف
RECIPIENT = "your_email@example.com"  # حط ايميل الاستقبال
PDF_NAME = f"Monthly_Auto_GRI_Report_{REPORT_YEAR}.pdf"


def auto_send_report():
    print("🔄 Running Auto Monthly Report Job...")

    # ------------- Build PDF -------------
    try:
        pdf_buffer = build_gri_pdf_report(REPORT_YEAR)
        pdf_bytes = pdf_buffer.getvalue()
        print("📄 PDF generated successfully.")
    except Exception as e:
        print("❌ Error generating PDF:", e)
        return

    # ------------- Send Email -------------
    try:
        send_pdf_via_email(
            receiver_email=RECIPIENT,
            pdf_bytes=pdf_bytes,
            pdf_name=PDF_NAME,
            year=REPORT_YEAR
        )
        print(f"📧 Email sent successfully to {RECIPIENT}")
    except Exception as e:
        print("❌ Error sending email:", e)


if __name__ == "__main__":
    # يمنع التشغيل غير المقصود
    now = datetime.now()
    print(f"⏰ Script started at: {now}")

    auto_send_report()
