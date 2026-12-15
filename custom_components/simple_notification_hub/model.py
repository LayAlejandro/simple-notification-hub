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
    return message in RESERVED or message.startswith("command_")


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


def overall(record: dict) -> str:
    if record.get("cancelled"):
        return INVALID
    statuses = {d["status"] for d in record["destinations"]}
    if not statuses:
        return INVALID
    if len(statuses) == 1:
        return next(iter(statuses))
    if FAILED in statuses:
        return "PARTIAL_FAILURE"
    return "MIXED_OUTCOMES"


def _field(name: str, value: object, indent: str = "") -> str:
    # Keep all content; indent continuation lines to distinguish them from metadata.
    text = str(value).replace("\r\n", "\n").replace("\r", "\\r")
    return f"{indent}{name}: " + text.replace("\n", "\n" + indent + "  ") + "\n"


def render_record(record: dict) -> str:
    lines = ["=" * 56 + "\n", _field("Timestamp", record["timestamp"]),
             _field("Request ID", record["id"])]
    if record.get("source"):
        lines.append(_field("Source", record["source"]))
    if record.get("context_id"):
        lines.append(_field("HA context ID", record["context_id"]))
    lines.append("\n")
    for name in ("title", "message"):
        original = record.get(name)
        sent = record.get("sent_" + name, original)
        if original != sent:
            lines += [_field("Original " + name, original), _field("Prepared " + name, sent)]
        else:
            lines.append(_field(name.capitalize(), original))
    for warning in record.get("warnings", []):
        lines.append(_field("Warning", warning))
    if record.get("cancelled"):
        lines.append(_field("Error", record["cancelled"]))
    if record["destinations"]:
        lines.append("\nDestinations:\n")
    for dest in record["destinations"]:
        lines.append("  " + dest["entity"] + "\n")
        for key, label in (("name", "Device"), ("platform", "Platform"), ("device_id", "HA device ID")):
            if dest.get(key):
                lines.append(_field(label, dest[key], "    "))
        status = dest["status"]
        lines += [_field("Result", status, "    "), _field("Meaning", DESCRIPTIONS[status], "    ")]
        if dest.get("receipt_at"):
            lines.append(_field("Receipt timestamp", dest["receipt_at"], "    "))
        if dest.get("error"):
            lines.append(_field("Error", dest["error"], "    "))
        if dest.get("severity"):
            lines.append(_field("Severity", dest["severity"], "    "))
    status = overall(record)
    lines += ["\n", _field("Result", status), _field("Meaning", DESCRIPTIONS[status]), "=" * 56 + "\n\n"]
    return "".join(lines)
