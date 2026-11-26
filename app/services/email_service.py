import os
import smtplib
from email.message import EmailMessage
from pathlib import Path


class EmailService:
    def send(self, recipient: str, subject: str, body: str):
        host = os.getenv("SMTP_HOST")
        if not host:
            Path("/tmp/fantagent-email.log").open("a", encoding="utf-8").write(
                f"TO: {recipient}\nSUBJECT: {subject}\n{body}\n---\n"
            )
            return {"sent": False, "mode": "development_log"}
        message = EmailMessage()
        message["From"] = os.getenv("SMTP_FROM", "noreply@fantagent.local")
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)
        port = int(os.getenv("SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASSWORD", ""))
            smtp.send_message(message)
        return {"sent": True, "mode": "smtp"}
