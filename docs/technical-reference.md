# Technical reference

Version: v.0.1.1 (Chismocita)

Simple Notification Hub (SNH) provides a single Home Assistant action for text notifications to Android, iOS and iPadOS Companion App devices and maintains an independent, persistent notification log. The calling automation or script determines the content, recipients, language, timing and conditions.

## Requirements

| Component | Minimum supported version |
| --- | --- |
| Home Assistant Core | 2026.12.0 |
| Android Companion App | 2026.11.1 |
| iOS Companion App | 2026.12.0 |
| iPadOS Companion App | 2026.12.0 |

SNH must be installed and configured. One instance is supported per Home Assistant installation. Destinations must be enabled Mobile App notification entities with registered Companion Apps and notification permissions. The user maintains compatible app versions; SNH does not check versions. See the [installation guide](installation.md) for installation and configuration.

## Polling

SNH is event-driven. It processes notification action requests, incoming receipt events and log operations as needed. It does not periodically poll devices or services. Enabling or disabling polling in Home Assistant does not affect SNH functionality. Polling is disabled on initial configuration; subsequent manual preferences are preserved. See the [installation guide](installation.md#polling-preference) for instructions.

## Action parameters

Action: `simple_notification_hub.send`

| Parameter | Location | Type | Required | Accepted values and limits |
| --- | --- | --- | --- | --- |
| `entity_id` | `target` (or `data`) | String or list of strings | Yes | One or more explicit Mobile App `notify` entity IDs |
| `title` | `data` | String | Yes | Nonblank single-line Unicode text; maximum 40 transmitted code points |
| `message` | `data` | String | Yes | Nonblank Unicode text; line breaks allowed; maximum 160 transmitted code points |

Select notification entities, not persons, device trackers, devices, areas or groups. SNH identifies each supported platform automatically. Entity IDs are normalized to lowercase with surrounding whitespace removed. The caller must have permission to control the selected entities. Invalid or unsupported individual destinations fail independently of other eligible destinations. Duplicate destinations are ignored and logged as a warning.

Home Assistant resolves templates before calling SNH. SNH receives decoded text without translating or interpreting it. The supported interface consists only of the three inputs listed above; URL, priority, attachments, action buttons and provider-specific parameters are not supported.

| Input condition | Outcome |
| --- | --- |
| Missing, non-string, empty or whitespace-only title or message | Cancel submission and log the issue |
| Missing or invalid destination collection, or no usable entity identifiers | Cancel submission and log the issue |
| Empty or non-string item in a destination list | Ignore the item and log a warning |
| Title containing a line separator | Cancel submission and log the issue |
| Reserved Companion App command | Cancel submission and log the issue |
| Title exceeds 40 code points | Transmit first 39 code points followed by `…`; log truncation |
| Message exceeds 160 code points | Transmit first 159 code points followed by `…`; log truncation |

These rules apply to requests that reach SNH. Home Assistant may reject malformed calls before invoking the integration.

### Action response

SNH returns no action response. Do not specify `response_variable` or assume that submission or delivery succeeds. Perform essential automation actions before calling SNH. Submission errors are logged; SNH does not retry or take corrective action. See [limitations and considerations](limitations.md#calling-automations-and-runaway-protection).

### Text composition

Truncation counts decoded Unicode code points, not UTF-8 bytes or displayed glyphs. YAML structural indentation and surrounding quotation marks do not count. Intentional spaces and decoded line breaks count. Use double-quoted YAML strings for predictable formatting; other valid YAML string styles and the visual action editor also work. The ellipsis (`…`, U+2026) counts as one code point and is included in the transmitted limit. The log retains original and prepared text when they differ.

| YAML text within double quotes | Decoded result | Unicode code points |
| --- | --- | ---: |
| `\n` | Line break | 1 |
| `\t` | Horizontal tab | 1 |
| `\"` | Double quotation mark | 1 |
| `'` | Single quotation mark | 1 |
| `\\` | Backslash | 1 |
| `\u00B0` | ° | 1 |
| `\u2026` | … | 1 |
| `\U0001F600` | 😀 | 1 |
| `\\n` | Literal backslash followed by n | 2 |

| Emoji | Code points |
| --- | ---: |
| 😀 🚨 🔋 🏠 💧 🔥 ✅ ❌ (each separately) | 1 |
| ⚠️ ❤️ 👍🏻 🇲🇽 (each separately) | 2 |
| 👨‍👩‍👧‍👦 | 7 |

Accented characters, symbols and emojis can appear directly in text. Composite emojis may contain multiple code points and can be split by truncation. SNH does not process HTML or Markdown. The Companion App and operating system determine the final rendering and expansion; full visible text is not guaranteed.

### Reserved commands

SNH rejects messages beginning with `command_` and the exact reserved values `request_location_update`, `clear_badge`, `clear_notification`, `update_complications`, `update_widgets`, `kiosk_show_screensaver`, `remove_channel` and `TTS`. Matching is case-sensitive and applies to both the original and prepared message. Use the appropriate native Home Assistant notification action for Companion App commands.

## Runaway automation protection

Protection operates per destination and compares the original title and message exactly (case-sensitive, including whitespace) with the normalized notification entity ID. It does not compare the truncated text or originating automation.

| Condition | Outcome |
| --- | --- |
| Same destination repeated in one request | Ignore additional occurrences; log a warning |
| Identical request in preceding 60 seconds | Suppress submission; log a warning |
| Third or subsequent identical request in rolling 300 seconds | Suppress submission; log an error |

The five-minute rule takes precedence. Suppressed requests count toward both windows. The current request is included in the five-minute count; an earlier request exactly 60 or 300 seconds old falls outside the corresponding window. A different destination is evaluated independently. Invalid or unsupported destinations and cancelled requests do not reserve a send slot. Recent protection history persists across restarts when local storage is available; it is independent of notification log clearing and retention. If history cannot be written, in-memory protection continues on a best-effort basis.

The windows are fixed in this version.

## Submission and receipts

Each valid, unsuppressed destination is processed independently. SNH requests a receipt for each submitted notification and records matching receipt events asynchronously while the corresponding log record exists. Receipt availability depends on the Companion App and transport. SNH does not wait for receipts, poll for them or impose receipt timeouts. A missing receipt leaves the recorded submission status unchanged. A receipt arriving after the associated record is removed is ignored. A receipt confirms Companion App processing, not display or reading.

A matching receipt can update an earlier submission status while retaining reported errors. Some underlying transport failures may not be visible to SNH. If local logging fails, SNH still attempts eligible submissions and reports the logging error through the Home Assistant system log.

## Configuration and log management

Open **Settings > Devices & services > Simple Notification Hub > Configure**. An administrator account is required for configuration and log management.

| Setting | Type | Default | Accepted values |
| --- | --- | ---: | --- |
| Retention (hours) | Whole number or blank | 48 | Zero or greater; zero or blank disables time-based expiration |
| Maximum log size (MB) | Whole number | 1,000 | 256–5,000 |

Retention has no configured upper input limit. One MB equals 1,000,000 bytes. The size limit always applies, including when time-based expiration is disabled. Space is allocated as needed rather than reserved. Very large records that cannot fit in the configured capacity may not be retained; eligible submissions continue. Reducing either limit may permanently delete older records. Leave sufficient disk space for logs, temporary exports and backups; see [disk space and backups](limitations.md#disk-space-and-backups).

| Operation | Behavior |
| --- | --- |
| Download notification log | Exports all records currently retained, including expired records not yet removed, as `simple_notification_hub_log.txt` (UTF-8); link expires after five minutes; authenticated administrator access required; no retention cleanup |
| Clear notification log | Confirmation required; permanently deletes retained log records; recent runaway protection history remains |
| Remove integration | SNH removal option requires confirmation; permanently deletes the local log and protection history; downloaded files and backups are unaffected |

Download records before removal if they need to be retained. Reinstallation starts with an empty log and default settings. Native Home Assistant removal also deletes the data but may not display the SNH-specific warning. See the [user guide](user-guide.md#manage-the-notification-log) for usage instructions and the [installation guide](installation.md#remove-the-integration) for removal.

## Log records

The local log stores one record per action request with destination-specific results. Each record contains a unique request ID, Home Assistant local processing timestamp with UTC offset (ISO 8601), Home Assistant context ID, the originating automation or script when an unambiguous context match is available, original title and message, prepared text when different, destination entity, platform, device name and identifier when available, submission outcome, warnings or errors, and any matching receipt timestamp. The record stores the message only once. Original and prepared fields describe the action input and text prepared for submission, not proof of device receipt. The source is best-effort; the context ID is available for further investigation.

The independent local log persists across restarts. SNH removes expired records on startup, notification processing and settings changes. When capacity is exceeded, it discards complete oldest log segments first; this may remove a small number of extra records. Receipt and result updates enforce the size limit if necessary. Downloads do not trigger cleanup. The configured log size limit does not include protection history or temporary export files.

The TXT export lists records in chronological storage order. Requests are timestamped when admitted to the log, so simultaneous requests have a consistent processing order. System clock changes may affect timestamp order. Continuation lines are indented for readability. Example log record:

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

## User responsibilities

The user selects the content and recipients and maintains supported Companion App versions, notification permissions, available disk space and access security for Home Assistant, logs, downloads and backups. SNH does not screen notification content for security or privacy, identify PII or redact sensitive information. See [limitations and considerations](limitations.md#security-privacy-and-user-responsibility).
