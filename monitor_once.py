
import json
import hashlib
from pathlib import Path

from app import check_availability, send_email_alert

STATE_FILE = Path("monitor_state.json")


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8"
    )


def main():
    print("Checking Star Cineplex...")

    result = check_availability()

    print("Status:", result["status"])
    print("Message:", result["message"])
    print("Showtimes:", result["locations"])

    state = load_state()

    if result["status"] != "BOOKING_OPEN":
        state["last_alert_signature"] = None
        save_state(state)
        return

    signature = hashlib.sha256(
        json.dumps(
            result["locations"],
            sort_keys=True
        ).encode("utf-8")
    ).hexdigest()

    if state.get("last_alert_signature") == signature:
        print("Duplicate alert skipped.")
        return

    body = [
        "Avengers: Doomsday showtime information detected.",
        "",
        "Priority branch: Bashundhara City",
        ""
    ]

    for location in result["locations"]:
        body.append(
            f'{location["priority"]}: {location["branch"]}'
        )
        body.append(
            "Times: " + ", ".join(location["times"])
        )
        body.append("")

    body.append(
        "Official page: "
        "https://starcineplex.com/movies/avengers-doomsday"
    )

    success = send_email_alert(
        "Avengers: Doomsday - Tickets/Showtimes detected",
        "\n".join(body)
    )

    if success:
        state["last_alert_signature"] = signature
        save_state(state)
        print("Alert email sent.")
    else:
        print("Email was not sent.")


if __name__ == "__main__":
    main()
