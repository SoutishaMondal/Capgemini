"""Email delivery — Brevo (HTTPS API), with Resend and SMTP as fallbacks.

Config-driven like every other optional integration in this app (Azure
OpenAI, Azure AI Search, Purview, Postgres, Redis...): if none of
Brevo/Resend/SMTP are configured, `send_email` returns False rather
than pretending to have sent anything. Callers are expected to fall
back to an honest demo-mode message in that case (see
main.py::forgot_password).

Render's free tier blocks outbound SMTP ports (25/465/587), so smtplib
alone doesn't work there. Brevo and Resend both send over plain HTTPS
(port 443), which free tiers do allow. Brevo is tried first because its
free tier delivers to any real recipient with no domain verification —
a better fit for a small team than Resend's unverified-domain limit
(which only delivers back to the account owner's own address).
"""
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import re
import smtplib

import httpx

from app import config


def _parse_from(email_from: str) -> tuple[str, str]:
    """Split 'Name <email@x.com>' into (name, email). Falls back to
    using the whole string as the email if there's no '<...>' part."""
    match = re.match(r"^\s*(.*?)\s*<(.+)>\s*$", email_from)
    if match:
        name, email = match.group(1).strip(), match.group(2).strip()
        return name or email, email
    return email_from, email_from


def _send_via_brevo(to_address: str, subject: str, body: str) -> bool:
    sender_name, sender_email = _parse_from(config.EMAIL_FROM)
    try:
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": config.BREVO_API_KEY,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            json={
                "sender": {"name": sender_name, "email": sender_email},
                "to": [{"email": to_address}],
                "subject": subject,
                "textContent": body,
            },
            timeout=10,
        )
        if resp.status_code >= 400:
            print(f"[email] Brevo API error {resp.status_code}: {resp.text}")
            return False
        return True
    except Exception as e:
        print(f"[email] Brevo request failed for {to_address}: {e}")
        return False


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
    """Send a plain-text email. Tries Brevo first (works on Render Free,
    delivers to any real recipient), then Resend, then falls back to
    SMTP. Returns True only if the message was actually handed off
    successfully."""
    if not to_address:
        return False

    if config.BREVO_CONFIGURED:
        return _send_via_brevo(to_address, subject, body)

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