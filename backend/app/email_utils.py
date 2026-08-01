"""Email delivery — Resend (HTTPS API) with SMTP as a fallback.

Config-driven like every other optional integration in this app (Azure
OpenAI, Azure AI Search, Purview, Postgres, Redis...): if neither Resend
nor SMTP are configured, `send_email` returns False rather than
pretending to have sent anything. Callers are expected to fall back
to an honest demo-mode message in that case (see main.py::forgot_password).

Render's free tier blocks outbound SMTP ports (25/465/587), so smtplib
alone doesn't work there. Resend sends over plain HTTPS (port 443),
which free tiers do allow, so it's tried first.
"""
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import smtplib

import httpx

from app import config


def _send_via_resend(to_address: str, subject: str, body: str) -> bool:
    try:
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {config.RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "from": config.EMAIL_FROM,
                "to": [to_address],
                "subject": subject,
                "text": body,
            },
            timeout=10,
        )
        if resp.status_code >= 400:
            print(f"[email] Resend API error {resp.status_code}: {resp.text}")
            return False
        return True
    except Exception as e:
        print(f"[email] Resend request failed for {to_address}: {e}")
        return False


def _send_via_smtp(to_address: str, subject: str, body: str) -> bool:
    msg = MIMEMultipart()
    msg["From"] = config.SMTP_FROM or config.SMTP_USER
    msg["To"] = to_address
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT, timeout=10) as server:
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.sendmail(msg["From"], [to_address], msg.as_string())
        return True
    except Exception as e:
        print(f"[email] SMTP send failed for {to_address}: {e}")
        return False


def send_email(to_address: str, subject: str, body: str) -> bool:
    """Send a plain-text email. Tries Resend first (works on Render Free),
    then falls back to SMTP if Resend isn't configured. Returns True only
    if the message was actually handed off successfully."""
    if not to_address:
        return False

    if config.RESEND_CONFIGURED:
        return _send_via_resend(to_address, subject, body)

    if config.SMTP_CONFIGURED:
        return _send_via_smtp(to_address, subject, body)

    return False

def send_otp_email(email: str, otp: str) -> bool:
    subject = "ComplianceAI - Email Verification OTP"

    body = f"""
Hello,

Welcome to ComplianceAI.

Your One-Time Password (OTP) is:

{otp}

This OTP is valid for 10 minutes.

If you did not request this verification, please ignore this email.

Regards,
ComplianceAI Team
"""

    return send_email(email, subject, body)


def send_welcome_email(email: str, username: str, temporary_password: str) -> bool:
    subject = "Welcome to ComplianceAI"

    body = f"""
Hello {username},

Your ComplianceAI account has been created successfully.

Login Email:
{email}

Temporary Password:
{temporary_password}

After your first login you will be asked to:

• Verify your email
• Change your password

Regards,
ComplianceAI Team
"""

    return send_email(email, subject, body)


def send_password_reset_email(email: str, otp: str) -> bool:
    subject = "ComplianceAI Password Reset"

    body = f"""
Hello,

We received a password reset request.

Your OTP is:

{otp}

This OTP expires in 10 minutes.

If you did not request a password reset, ignore this email.

Regards,
ComplianceAI Team
"""

    return send_email(email, subject, body)


def send_password_changed_email(email: str) -> bool:
    subject = "Password Changed Successfully"

    body = """
Hello,

Your ComplianceAI password has been changed successfully.

If you did not perform this action, contact your administrator immediately.

Regards,
ComplianceAI Team
"""

    return send_email(email, subject, body)