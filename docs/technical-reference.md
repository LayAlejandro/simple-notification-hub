# Technical reference

## Polling

SNH is event-driven. It processes notification action requests, incoming receipt events and log operations as needed. It does not periodically poll devices or services. Enabling or disabling polling in Home Assistant does not affect SNH functionality. See the [installation guide](installation.md#polling-preference) for the default setting and how to change it.

## Action parameters

Action: `simple_notification_hub.send`

| Parameter | Location | Required | Accepted value |
| --- | --- | --- | --- |
| `entity_id` | `target` (or `data`) | Yes | One explicit `notify` entity ID or a list of IDs from Mobile App |
| `title` | `data` | Yes | Nonempty single-line Unicode text; up to 40 code points transmitted |
| `message` | `data` | Yes | Nonempty Unicode text, including line breaks; up to 160 code points transmitted |

Home Assistant resolves templates before submitting the action. SNH accepts decoded strings, does not translate or interpret their content, and does not expose platform-specific notification parameters. A title containing a line separator, blank or missing title/message, missing destinations, or a reserved Companion App command cancels submission and is logged when the request reaches SNH. Invalid individual targets fail independently when other valid targets are supplied. Home Assistant may reject malformed calls before the action receives them.

Truncation counts Unicode code points rather than bytes or grapheme clusters. Text exceeding a limit is shortened to the first 39 or 159 code points respectively, followed by one ellipsis (`…`). The log retains the original and prepared text when they differ. The title and message are passed to the transport as prepared. Native rendering may differ. See [text composition](user-guide.md#compose-text) for practical examples.

SNH rejects messages beginning with `command_`, and the exact reserved values `request_location_update`, `clear_badge`, `clear_notification`, `update_complications`, `update_widgets`, `kiosk_show_screensaver`, `remove_channel` and `TTS`. These restrictions prevent notification commands from being used as text messages. The public interface has no URL, priority, attachment or button parameter.

## Runaway automation protection

Protection operates per destination and compares the original title and message exactly (case-sensitive, including whitespace) with the normalized notification entity ID. It does not compare the truncated text or originating automation.

| Condition | Outcome |
| --- | --- |
| Same destination repeated in one request | Ignore additional occurrences; log a warning |
| Identical request in preceding 60 seconds | Suppress submission; log a warning |
| Third or subsequent identical request in rolling 300 seconds | Suppress submission; log an error |

The five-minute rule takes precedence. Suppressed requests count toward both windows. The current request is included in the five-minute count; an earlier request exactly 60 or 300 seconds old falls outside the corresponding window. A different destination is evaluated independently. Invalid or unsupported destinations and cancelled requests do not reserve a send slot. Recent protection history persists across restarts when local storage is available; it is independent of notification log clearing and retention. If history cannot be written, in-memory protection continues on a best-effort basis.

The windows are fixed in this release. Configurable protection intervals are an approved future improvement.

## Log records

The local log stores one record per action request with destination-specific results. Each record contains a unique request ID, Home Assistant local processing timestamp with UTC offset (ISO 8601), Home Assistant context ID, the originating automation or script when an unambiguous context match is available, original title and message, prepared text when different, destination entity, platform, device name and identifier when available, submission outcome, warnings or errors, and any matching receipt timestamp. The record stores the message only once. Original and prepared fields describe the action input and text prepared for submission, not proof of device receipt. The source is best-effort; the context ID is available for further investigation.

The independent local log is stored in `.storage/simple_notification_hub/` under the Home Assistant configuration directory. It persists across restarts. Retention and size configuration are described in the [installation guide](installation.md#configure-storage). SNH removes expired records on startup, notification processing and settings changes. When capacity is exceeded, it discards complete oldest log segments first; this may remove a small number of extra records. Receipt and result updates enforce the size limit if necessary. Downloads do not trigger cleanup. Internal protection history and temporary export files are separate from the notification log size limit.

The TXT export lists segments oldest first and records in timestamp order within each segment. Requests are timestamped when admitted to the log, so simultaneous requests have a consistent processing order. System clock changes may affect timestamp order. Continuation lines are indented for readability. Simulated log record:

```text
========================================================
Timestamp: 2026-12-14T02:34:17-06:00
Request ID: 0123456789abcdef0123456789abcdef
Source: automation.garage_door_warning
HA context ID: 01EXAMPLECONTEXT

Title: Garage door open
Message: The garage door has remained open
  for more than ten minutes.

Destinations:
  notify.your_phone
    Platform: Android
    Result: SUBMISSION_COMPLETED
    Meaning: Submission returned without a reported error; device receipt is not confirmed.
  notify.your_ipad
    Platform: iPadOS
    Result: SUBMISSION_FAILED
    Meaning: Submission could not be performed or reported an error.
    Error: Device is not connected to local push and has no cloud push registration
    Severity: ERROR

Result: PARTIAL_FAILURE
Meaning: At least one destination failed; another has a different outcome.
========================================================
```

## Log statuses

| Status | Meaning |
| --- | --- |
| `SUBMISSION_COMPLETED` | Submission returned without a reported error; device receipt is not confirmed. |
| `DEVICE_RECEIPT_CONFIRMED` | A matching Companion App receipt was recorded; display or reading is not confirmed. |
| `SUBMISSION_FAILED` | Submission could not be performed or reported an error. |
| `SUBMISSION_PENDING` | Submission has not completed; this may appear during an active request. |
| `SUBMISSION_INTERRUPTED` | Home Assistant stopped before a submission result was recorded. |
| `CANCELLED_INVALID_REQUEST` | Required notification information is missing or invalid. |
| `SUPPRESSED_DUPLICATE` | An identical request occurred within the preceding 60 seconds. |
| `SUPPRESSED_RUNAWAY` | More than two identical requests occurred within the rolling 300-second window. |
| `PARTIAL_FAILURE` | At least one destination failed; another has a different outcome (request summary). |
| `MIXED_OUTCOMES` | Destinations have different recorded outcomes (request summary). |

The log includes the meaning of each status. Warnings, errors and receipts remain associated with the original request; SNH performs no corrective action. A receipt is stronger evidence than submission status and can update a prior status, while any reported submission error remains in the record. A missing receipt does not change the status. No receipt-specific timeout applies. See [receipt behavior](limitations.md#submission-and-receipts).
