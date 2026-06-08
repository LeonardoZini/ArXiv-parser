import os
import smtplib
import subprocess
import sys
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SUMMARY_DIR = ROOT / "summary"


def normalize_date_token(value: str) -> str:
    return value.strip().replace("-", "_")


def run_step(*args: str) -> None:
    completed = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(args)}\n"
            f"stdout:\n{completed.stdout}\n"
            f"stderr:\n{completed.stderr}"
        )


def build_target_date() -> str:
    raw_value = os.environ.get("NEWSLETTER_DATE")
    if raw_value:
        return normalize_date_token(raw_value)
    return date.today().strftime("%Y_%m_%d")


def send_summary_email(date_token: str) -> None:
    smtp_host = os.environ["SMTP_HOST"]
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_username = os.environ["SMTP_USERNAME"]
    smtp_password = os.environ["SMTP_PASSWORD"]
    mail_from = os.environ["MAIL_FROM"]
    mail_to = [address.strip() for address in os.environ["MAIL_TO"].split(",") if address.strip()]
    use_tls = os.environ.get("SMTP_USE_TLS", "true").lower() != "false"

    summary_path = SUMMARY_DIR / f"{date_token}.md"
    summary_html_path = SUMMARY_DIR / f"{date_token}.html"
    summary_text = summary_path.read_text(encoding="utf-8")
    summary_html = summary_html_path.read_text(encoding="utf-8") if summary_html_path.exists() else None

    message = EmailMessage()
    message["Subject"] = f"arXiv summary {date_token}"
    message["From"] = mail_from
    message["To"] = ", ".join(mail_to)
    message.set_content(summary_text)
    if summary_html:
        message.add_alternative(summary_html, subtype="html")

    with smtplib.SMTP(smtp_host, smtp_port, timeout=60) as server:
        if use_tls:
            server.starttls()
        server.login(smtp_username, smtp_password)
        server.send_message(message)


def main() -> None:
    date_token = build_target_date()
    run_step("downloader.py", "--date", date_token)
    run_step("parser.py", "--date", date_token)
    run_step("summary.py", date_token)
    send_summary_email(date_token)
    print(f"Finished daily newsletter pipeline for {date_token} at {datetime.now().isoformat()}")


if __name__ == "__main__":
    main()
