"""
Notifier - Sends the credit-decision email via SMTP, with a simulated fallback

If SMTP credentials are not configured (or sending fails), the full rendered
email payload is returned instead so the frontend can always show a preview.
"""
import os
import smtplib
import logging
from email.message import EmailMessage
from typing import Dict

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()

EMAIL_SUBJECT = "Your GeoSmart credit limit update"

ACTION_HEADLINE = {
    "increase": "we're pleased to offer a temporary credit limit increase",
    "decrease": "we're adjusting your credit limit as a precaution",
    "no_change": "your credit limit remains unchanged",
}


def build_email_body(customer_name: str, decision: Dict) -> str:
    """Render a plain-text email body from the decision dict."""
    d = decision.get("decision", {})
    reasoning = decision.get("reasoning", [])

    headline = ACTION_HEADLINE.get(d.get("action"), "your credit profile was reviewed")
    current = d.get("current_limit", 0)
    recommended = d.get("recommended_limit", 0)
    change_pct = d.get("change_pct", 0)

    lines = [
        f"Dear {customer_name},",
        "",
        f"Based on a review of your account, {headline}.",
        "",
        f"  Current limit:     ₹{current:,.0f}",
        f"  Recommended limit: ₹{recommended:,.0f}",
        f"  Change:            {change_pct:+.0f}%",
        "",
        "Why:",
    ]
    for bullet in reasoning:
        lines.append(f"  • {bullet}")
    lines += [
        "",
        "Note: This is a recommendation generated for demonstration purposes and "
        "does not represent an actual change to your account or financial advice.",
        "",
        "— GeoSmart Credit Enablement",
    ]
    return "\n".join(lines)


def send_decision_email(to_email: str, customer_name: str, decision: Dict) -> Dict:
    """
    Send the decision email. Returns a payload describing the outcome.

    Modes:
      - "smtp": a real message was sent.
      - "simulated": no credentials, or sending failed; body returned for preview.

    Never raises.
    """
    body = build_email_body(customer_name, decision)

    host = os.getenv("SMTP_HOST")
    user = os.getenv("SMTP_USER")
    password = os.getenv("SMTP_PASSWORD")
    sender = os.getenv("SMTP_FROM", user or "no-reply@geosmart.demo")

    base = {"to": to_email, "subject": EMAIL_SUBJECT, "body": body}

    if not (host and user and password):
        logger.info("SMTP credentials not configured — returning simulated email")
        return {"sent": False, "mode": "simulated", "error": None, **base}

    try:
        port = int(os.getenv("SMTP_PORT", "587"))
        use_tls = os.getenv("SMTP_USE_TLS", "true").lower() != "false"

        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to_email
        msg["Subject"] = EMAIL_SUBJECT
        msg.set_content(body)

        logger.info(f"Sending decision email via SMTP {host}:{port} to {to_email}")
        with smtplib.SMTP(host, port, timeout=15) as server:
            if use_tls:
                server.starttls()
            server.login(user, password)
            server.send_message(msg)

        logger.info("✓ Decision email sent via SMTP")
        return {"sent": True, "mode": "smtp", "error": None, **base}

    except Exception as e:
        logger.error(f"✗ SMTP send failed, falling back to simulated: {e}", exc_info=True)
        return {"sent": False, "mode": "simulated", "error": str(e), **base}
