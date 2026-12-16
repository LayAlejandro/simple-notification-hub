"""Notification text, duplicate keys and human-readable log formatting."""
import hashlib
import json
from .const import (DUPLICATE, DUPLICATE_SECONDS, FAILED, INTERRUPTED, INVALID,
                    PENDING, RECEIVED, RUNAWAY, RUNAWAY_LIMIT, RUNAWAY_SECONDS, SUBMITTED)

RESERVED = frozenset({"request_location_update", "clear_badge", "clear_notification",
    "update_complications", "update_widgets", "kiosk_show_screensaver", "remove_channel",
    "TTS"})

DESCRIPTIONS = {
    PENDING: "Submission has not completed.",
    SUBMITTED: "Submission returned without a reported error; device receipt is not confirmed.",
    RECEIVED: "A matching Companion App receipt was recorded; display or reading is not confirmed.",
    FAILED: "Submission could not be performed or reported an error.",
    INTERRUPTED: "Home Assistant stopped before a submission result was recorded.",
    INVALID: "Required notification information is missing or invalid.",
    DUPLICATE: "An identical request occurred within the preceding 60 seconds.",
    RUNAWAY: "More than two identical requests occurred within the rolling 300-second window.",
    "PARTIAL_FAILURE": "At least one destination failed; another has a different outcome.",
    "MIXED_OUTCOMES": "Destinations have different recorded outcomes.",
}


def truncate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def reserved(message: str) -> bool:
    return message in RESERVED or message.startswith(("command_", "kiosk_"))


def fingerprint(title: str, message: str, destination: str) -> str:
    data = json.dumps([title, message, destination], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def protection(previous: list[float], now: float) -> tuple[str | None, list[float]]:
    recent = [t for t in previous if now - RUNAWAY_SECONDS < t <= now]
    if len(recent) >= RUNAWAY_LIMIT:
        result = RUNAWAY
    elif any(now - DUPLICATE_SECONDS < t for t in recent):
        result = DUPLICATE
    else:
        result = None
    # Two most recent prior requests suffice to decide the next request.
    return result, sorted([*recent, now])[-RUNAWAY_LIMIT:]


def single_line(text: str) -> bool:
    return not any(ch in text for ch in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029")


def _field(name: str, value: object) -> str:
    text = str(value).replace("\r\n", "\n").replace("\r", "\\r")
    return f"{name}: " + text.replace("\n", "\n  ") + "\n"


def render_record(record: dict) -> str:
    lines = ["=" * 56 + "\n", _field("Timestamp", record["timestamp"])]
    for key, label in (("request_id", "Request ID"), ("source", "Source"),
                       ("entity", "Destination"), ("platform", "Platform"),
                       ("title", "Title"), ("message", "Message"),
                       ("severity", "Severity"), ("event", "Event"),
                       ("details", "Details"), ("status", "Result"),
                       ("receipt_at", "Receipt timestamp")):
        if record.get(key) is not None:
            lines.append(_field(label, record[key]))
    if record.get("status") in DESCRIPTIONS:
        lines.append(_field("Meaning", DESCRIPTIONS[record["status"]]))
    return "".join(lines) + "\n"
