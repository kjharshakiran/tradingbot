"""Trade and risk event notifications via email and logging."""

import logging
import os
import smtplib
from email.message import EmailMessage

log = logging.getLogger(__name__)


class Notifier:
    """Send notifications for trades, errors, and risk events.

    Reads SMTP config from environment variables (see .env.example).
    Falls back to logging-only if SMTP is not configured.
    """

    def __init__(self):
        self.smtp_host = os.environ.get("SMTP_HOST")
        self.smtp_port = int(os.environ.get("SMTP_PORT", "587"))
        self.smtp_user = os.environ.get("SMTP_USER")
        self.smtp_password = os.environ.get("SMTP_PASSWORD")
        self.notify_to = os.environ.get("NOTIFY_TO")

        self.email_enabled = all([
            self.smtp_host, self.smtp_user, self.smtp_password, self.notify_to
        ])

        if self.email_enabled:
            log.info("Email notifications enabled — sending to %s", self.notify_to)
        else:
            log.info("Email not configured — notifications will be logged only")

    def send(self, message: str, subject: str = "Trading Bot Alert"):
        """Send a notification. Always logs; emails if configured."""
        log.info("NOTIFICATION: %s", message)

        if self.email_enabled:
            self._send_email(subject, message)

    def _send_email(self, subject: str, body: str):
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = self.smtp_user
            msg["To"] = self.notify_to
            msg.set_content(body)

            with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                server.starttls()
                server.login(self.smtp_user, self.smtp_password)
                server.send_message(msg)

            log.info("Email sent: %s", subject)
        except Exception:
            log.exception("Failed to send email")
