
import os
import re
import json
import hashlib
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from email.message import EmailMessage
import smtplib

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from apscheduler.schedulers.background import BackgroundScheduler
from playwright.sync_api import sync_playwright

load_dotenv()

app = FastAPI(title="Star Cineplex Ticket Monitor")

TZ = ZoneInfo("Asia/Dhaka")
MOVIE_NAME = "Avengers: Doomsday"
MOVIE_URL = "https://starcineplex.com/movies/avengers-doomsday"
CHECK_INTERVAL_MINUTES = 30

SENDER_EMAIL = os.getenv("SENDER_EMAIL", "")
GMAIL_APP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")

RECEIVER_EMAILS = [
    e.strip()
    for e in os.getenv("RECEIVER_EMAILS", "").split(",")
    if e.strip()
]

PRIMARY_BRANCH = "Bashundhara City"

SECONDARY_BRANCHES = [
    "Bangladesh Military Museum",
    "Centrepoint",
    "Finlay Square",
    "Shimanto Shambhar",
    "Shimanto Tower",
    "SKS Tower",
    "Sony Square",
    "Bali Arcade",
]

BRANCHES = [PRIMARY_BRANCH] + SECONDARY_BRANCHES
STATE_FILE = "alert_state.json"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger("star_monitor")

scheduler = BackgroundScheduler(timezone=TZ)

last_check_time = "Not checked yet"
last_check_status = "WAITING"
last_check_message = "Waiting for first check."

last_result = {
    "status": "WAITING",
    "message": "Waiting for first check.",
    "locations": []
}


def load_alert_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def save_alert_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def send_email_alert(subject, body):
    if not all([
        SENDER_EMAIL,
        RECEIVER_EMAILS,
        GMAIL_APP_PASSWORD
    ]):
        logger.warning("Email configuration incomplete.")
        return False

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SENDER_EMAIL
    msg["To"] = ", ".join(RECEIVER_EMAILS)
    msg.set_content(body)

    try:
        with smtplib.SMTP_SSL(
            "smtp.gmail.com", 465, timeout=20
        ) as smtp:
            smtp.login(SENDER_EMAIL, GMAIL_APP_PASSWORD)
            smtp.send_message(msg, to_addrs=RECEIVER_EMAILS)

        logger.info("Email sent successfully.")
        return True

    except Exception:
        logger.exception("Email sending failed.")
        return False


def find_showtimes(page_text):
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    found = []

    time_pattern = re.compile(
        r"\b(?:1[0-2]|0?[1-9]):[0-5]\d\s?(?:AM|PM)\b",
        re.IGNORECASE
    )

    for branch in BRANCHES:
        for index, line in enumerate(lines):
            if branch.casefold() not in line.casefold():
                continue

            nearby = lines[index:index + 15]
            section = "\n".join(nearby)

            times = time_pattern.findall(section)
            has_show_details = bool(
                re.search(
                    r"\b(?:Hall|Format|Premium|Standard|seats?)\b|৳|BDT",
                    section,
                    re.IGNORECASE
                )
            )

            if times and has_show_details:
                found.append({
                    "branch": branch,
                    "times": sorted(set(times)),
                    "priority": (
                        "PRIMARY"
                        if branch == PRIMARY_BRANCH
                        else "SECONDARY"
                    )
                })
                break

    return found


def check_availability():
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()

            page.goto(
                MOVIE_URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            page.wait_for_timeout(8000)

            title = page.title()
            final_url = page.url
            page_text = page.locator("body").inner_text()

            browser.close()

        # Updated page verification
        if "Avengers" not in title:
            return {
                "status": "ERROR",
                "message": (
                    f"Page verification failed. "
                    f"Title: {title!r}, URL: {final_url}"
                ),
                "locations": []
            }

        lower_text = page_text.casefold()

        if any(word in lower_text for word in [
            "verify you are human",
            "access denied",
            "captcha",
            "too many requests"
        ]):
            return {
                "status": "BLOCKED",
                "message": (
                    "The website did not allow a normal page check. "
                    "No restriction was bypassed."
                ),
                "locations": []
            }

        locations = find_showtimes(page_text)

        if locations:
            return {
                "status": "BOOKING_OPEN",
                "message": "Visible branch showtime information detected.",
                "locations": locations
            }

        if "bookings open closer to release" in lower_text:
            return {
                "status": "BOOKING_CLOSED",
                "message": "The official page says bookings open closer to release.",
                "locations": []
            }

        return {
            "status": "NO_SHOWTIMES",
            "message": "No verifiable branch showtimes were found.",
            "locations": []
        }

    except Exception as error:
        logger.exception("Availability check failed.")
        return {
            "status": "ERROR",
            "message": str(error),
            "locations": []
        }


def scheduled_check():
    global last_check_time
    global last_check_status
    global last_check_message
    global last_result

    logger.info("Starting ticket check.")

    result = check_availability()

    last_check_time = datetime.now(TZ).isoformat()
    last_check_status = result["status"]
    last_check_message = result["message"]
    last_result = result

    logger.info("Check result: %s", result["status"])

    if result["status"] != "BOOKING_OPEN":
        return

    signature_data = json.dumps(
        result["locations"],
        sort_keys=True
    )

    signature = hashlib.sha256(
        signature_data.encode("utf-8")
    ).hexdigest()

    state = load_alert_state()

    if state.get("last_alert_signature") == signature:
        logger.info("Duplicate alert skipped.")
        return

    lines = [
        "Avengers: Doomsday ticket/showtime information detected.",
        "",
        "Priority: Bashundhara City first",
        ""
    ]

    for location in result["locations"]:
        lines.append(
            f'{location["priority"]}: {location["branch"]}'
        )
        lines.append(
            "Times: " + ", ".join(location["times"])
        )
        lines.append("")

    lines.append("Official page:")
    lines.append(MOVIE_URL)

    subject = "Avengers: Doomsday - Star Cineplex showtimes detected"

    if send_email_alert(subject, "\n".join(lines)):
        state["last_alert_signature"] = signature
        save_alert_state(state)


@app.on_event("startup")
async def start_scheduler():
    if not scheduler.running:
        scheduler.add_job(
            scheduled_check,
            trigger="interval",
            minutes=CHECK_INTERVAL_MINUTES,
            id="ticket_check",
            replace_existing=True,
            max_instances=1,
            next_run_time=datetime.now(TZ)
        )
        scheduler.start()
        logger.info("Scheduler started.")


@app.on_event("shutdown")
async def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)


@app.get("/api/status")
async def api_status():
    return {
        "movie": MOVIE_NAME,
        "movie_url": MOVIE_URL,
        "interval_minutes": CHECK_INTERVAL_MINUTES,
        "checked_at": datetime.now(TZ).isoformat(),
        "last_check_time": last_check_time,
        "last_check_status": last_check_status,
        "last_check_message": last_check_message,
        "scheduler_running": scheduler.running,
        "sender_email": SENDER_EMAIL,
        "receiver_emails": RECEIVER_EMAILS,
        "email_configured": bool(
            SENDER_EMAIL and RECEIVER_EMAILS and GMAIL_APP_PASSWORD
        ),
        **last_result
    }


@app.get("/", response_class=HTMLResponse)
async def dashboard():
    data = await api_status()

    secondary = ", ".join(SECONDARY_BRANCHES)
    receivers = ", ".join(RECEIVER_EMAILS)

    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Star Cineplex Monitor</title>
<style>
body {{
    font-family: Arial, sans-serif;
    background: #101827;
    color: #eef2ff;
    padding: 28px;
}}
main {{
    max-width: 760px;
    margin: auto;
    background: #1c293b;
    padding: 24px;
    border-radius: 16px;
}}
a {{ color: #93c5fd; }}
p {{ line-height: 1.6; }}
</style>
</head>
<body>
<main>
<h1>Star Cineplex Ticket Monitor</h1>
<p><b>Movie:</b> {MOVIE_NAME}</p>
<p><b>Check interval:</b> {CHECK_INTERVAL_MINUTES} minutes</p>
<p><b>Primary Branch:</b> {PRIMARY_BRANCH}</p>
<p><b>Secondary Branches:</b> {secondary}</p>
<hr>
<h2>Monitoring Status</h2>
<p><b>Scheduler:</b> {"RUNNING" if scheduler.running else "STOPPED"}</p>
<p><b>Last Check:</b> {last_check_time}</p>
<p><b>Status:</b> {last_check_status}</p>
<p>{last_check_message}</p>
<hr>
<h2>Detected Showtimes</h2>
<pre>{json.dumps(last_result["locations"], indent=2, ensure_ascii=False)}</pre>
<hr>
<h2>Email Configuration</h2>
<p><b>Sender:</b> {SENDER_EMAIL}</p>
<p><b>Receivers:</b> {receivers}</p>
<p><b>Email configured:</b> {data["email_configured"]}</p>
<p><a href="/api/status">View API status</a></p>
<p><a href="{MOVIE_URL}" target="_blank">Official Movie Page</a></p>
</main>
</body>
</html>"""
