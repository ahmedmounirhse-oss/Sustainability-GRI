# src/email_sender.py
from dotenv import load_dotenv
load_dotenv()

import os
import smtplib
from email.message import EmailMessage
from typing import List, Union, Optional

# Support both names in .env for backward-compatibility
EMAIL_SENDER = os.getenv("EMAIL_SENDER") or os.getenv("EMAIL_ADDRESS")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD") or os.getenv("EMAIL_PASS") or os.getenv("EMAIL_PASSWORD")  # try common names

SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))

if not EMAIL_SENDER or not EMAIL_PASSWORD:
    raise ValueError("Missing EMAIL_SENDER / EMAIL_ADDRESS or EMAIL_PASSWORD in .env")

def _normalize_recipients(recipients: Union[str, List[str], None]) -> List[str]:
    if not recipients:
        return []
    if isinstance(recipients, str):
        # support comma or semicolon separated strings
        return [r.strip() for r in recipients.replace(";", ",").split(",") if r.strip()]
    if isinstance(recipients, list):
        return [r.strip() for r in recipients if isinstance(r, str) and r.strip()]
    return []

def send_pdf_via_email(
    receiver_emails: Optional[Union[str, List[str]]] = None,
    # backward-compatible alias:
    receiver_email: Optional[Union[str, List[str]]] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_name: str = "report.pdf",
    subject: Optional[str] = None,
    body: Optional[str] = None,
    cc: Optional[Union[str, List[str]]] = None,
    bcc: Optional[Union[str, List[str]]] = None,
    # accept extra unused kwargs (e.g., year) so callers with additional args won't fail
    **kwargs
):
    """
    Send PDF (bytes) as attachment.
    - Accepts receiver_emails (str or list) OR receiver_email (compat).
    - pdf_bytes: required (bytes)
    - pdf_name: filename for attachment
    - subject/body optional
    - cc/bcc optional
    """

    # Resolve recipients (compatibility)
    if receiver_emails is None and receiver_email is not None:
        receiver_emails = receiver_email

    receivers = _normalize_recipients(receiver_emails)
    if not receivers:
        raise ValueError("No receiver email provided. Use receiver_emails or receiver_email.")

    if not pdf_bytes:
        raise ValueError("pdf_bytes is required (pass the PDF content as bytes).")

    # Build message
    msg = EmailMessage()
    msg["From"] = EMAIL_SENDER
    msg["To"] = ", ".join(receivers)
    if cc:
        msg["Cc"] = ", ".join(_normalize_recipients(cc))
    if bcc:
        # bcc not put in headers typically
        pass

    msg["Subject"] = subject or f"Sustainability GRI Report - {pdf_name}"
    msg.set_content(body or "Please find attached the requested GRI PDF report.")

    # Attach PDF
    msg.add_attachment(pdf_bytes, maintype="application", subtype="pdf", filename=pdf_name)

    # Compose full recipients list (to + cc + bcc)
    all_recipients = receivers + _normalize_recipients(cc) + _normalize_recipients(bcc)

    # Send via SMTP
    try:
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=30) as server:
            server.ehlo()
            # Start TLS when port 587
            if SMTP_PORT == 587:
                server.starttls()
                server.ehlo()
            server.login(EMAIL_SENDER, EMAIL_PASSWORD)
            server.send_message(msg, from_addr=EMAIL_SENDER, to_addrs=all_recipients)
    except smtplib.SMTPAuthenticationError as e:
        # more explicit guidance
        raise RuntimeError(f"SMTP authentication failed: {e}. Check EMAIL_SENDER / EMAIL_PASSWORD and 'Allow less secure apps' or app-password settings for Gmail.")
    except Exception as e:
        raise RuntimeError(f"Failed to send email: {e}")
