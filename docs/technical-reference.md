# Technical reference

Version: v.0.4.0 (Chismocita)

Simple Notification Hub (SNH) provides a single Home Assistant action for text notifications to Android, iOS and iPadOS Companion App devices and maintains separate persistent Notification and Diagnostic Logs. The calling automation or script determines the content, recipients, language, timing and conditions.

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

Select notification entities, not persons, device trackers, devices, areas or groups. SNH identifies each supported platform automatically. Entity IDs are normalized to lowercase with surrounding whitespace removed. The caller must have permission to control the selected entities. Invalid or unsupported individual destinations fail independently of other eligible destinations. Duplicate destinations are ignored and recorded as a warning in the Diagnostic Log.

Home Assistant resolves templates before calling SNH. SNH receives decoded text without translating or interpreting it. The supported interface consists only of the three inputs listed above; URL, priority, attachments, action buttons and provider-specific parameters are not supported. Extra input fields that reach SNH are ignored and their names are recorded in the Diagnostic Log; valid inputs continue to be processed.

| Input condition | Outcome |
| --- | --- |
| Missing, non-string, empty or whitespace-only title or message | Cancel submission and log the issue |
| Missing or invalid destination collection, or no usable entity identifiers | Cancel submission and log the issue |
| Empty or non-string item in a destination list | Ignore the item and record an error in the Diagnostic Log |
| Title containing a line separator | Cancel submission and log the issue |
| Reserved Companion App command | Cancel submission and log the issue |
| Title exceeds 40 code points | Transmit first 39 code points followed by `…`; log truncation |
| Message exceeds 160 code points | Transmit first 159 code points followed by `…`; log truncation |

These rules apply to requests that reach SNH. Home Assistant may reject malformed calls before invoking the integration.

### Action response

SNH returns no action response. Do not specify `response_variable` or assume that submission or delivery succeeds. Perform essential automation actions before calling SNH. Submission errors are logged; SNH does not retry or take corrective action. See [limitations and considerations](limitations.md#calling-automations-and-runaway-protection).

### Text composition

Truncation counts decoded Unicode code points, not UTF-8 bytes or displayed glyphs. YAML structural indentation and surrounding quotation marks do not count. Intentional spaces and decoded line breaks count. Use double-quoted YAML strings for predictable formatting; other valid YAML string styles and the visual action editor also work. The ellipsis (`…`, U+2026) counts as one code point and is included in the transmitted limit. The Notification Log retains only the submitted title and message. The Diagnostic Log records the original value of a truncated field.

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

SNH rejects messages beginning with `command_` or `kiosk_` and the exact reserved values `request_location_update`, `clear_badge`, `clear_notification`, `update_complications`, `update_widgets`, `remove_channel` and `TTS`. Matching is case-sensitive and applies to both the original and prepared message. Use the appropriate native Home Assistant notification action for Companion App commands.

## Runaway automation protection

Protection operates per destination and compares the original title and message exactly (case-sensitive, including whitespace) with the normalized notification entity ID. It does not compare the truncated text or originating automation.

| Condition | Outcome |
| --- | --- |
| Same destination repeated in one request | Ignore additional occurrences; log a warning |
| Identical request in the configured duplicate interval | Suppress submission; log a warning |
| Configured runaway threshold reached within its rolling interval | Suppress submission; log an error |

Runaway protection takes precedence. Suppressed requests count toward both windows. The current request is included in the runaway count; an earlier request exactly as old as the corresponding interval falls outside that window. An interval of zero disables only its corresponding protection. Both intervals can be disabled; valid requests still contribute to recent protection history. A different destination is evaluated independently. Invalid or unsupported destinations and cancelled requests do not reserve a send slot. Recent protection history covers up to 60 minutes regardless of the configured intervals, including when both protections are disabled. Enough recent requests are retained to evaluate any supported threshold. Expired requests do not count; housekeeping removes expired history during startup, request processing and configuration changes. History persists across restarts when local storage is available and is independent of both logs and their retention. Changes to protection settings apply to subsequent evaluations when saved, without a restart or a history reset. If history cannot be written, in-memory protection continues on a best-effort basis; recent reservations are reconciled when storage becomes available.

The windows are fixed in this version.

## Submission and receipts

Each valid, unsuppressed destination is processed independently. SNH requests a receipt for each submitted notification and records matching receipt events asynchronously while the corresponding log record exists. Receipt availability depends on the Companion App and transport. SNH does not wait for receipts, poll for them or impose receipt timeouts. A missing receipt leaves the recorded submission status unchanged. A receipt arriving after the associated record is removed is ignored. A receipt confirms Companion App processing, not display or reading.

A matching receipt can update a submitted destination. If a later transport error is reported, the unconfirmed submission is removed from the Notification Log and the error is recorded in the Diagnostic Log. An already confirmed receipt is retained. Some underlying transport failures may not be visible to SNH. If local logging fails, SNH still attempts eligible submissions and reports the logging error through the Diagnostic Log when available and the Home Assistant system log.

## Configuration and log management

Open **Settings > Devices & services > Simple Notification Hub > Configure**. Administrator access is required for configuration and log downloads.

All six settings are available during initial setup. After setup, select **Log settings** or **Automation protection settings** to change the corresponding values independently.

| Setting | Type | Default | Minimum | Maximum |
| --- | --- | ---: | ---: | ---: |
| Notification Log retention (days) | Whole number | 7 | 0 | 366 |
| Maximum Notification Log size (MB) | Whole number | 50 | 10 | 250 |
| Maximum Diagnostic Log size (MB) | Whole number | 10 | 1 | 50 |
| Duplicate protection interval (seconds) | Whole number | 60 | 0 | 600 |
| Runaway protection interval (minutes) | Whole number | 5 | 0 | 60 |
| Runaway protection threshold (requests) | Whole number | 3 | 2 | 20 |

The runaway threshold is the request number at which suppression starts (including the current request), not the number of requests permitted. With the defaults, an identical request in the preceding 60 seconds is suppressed as a duplicate unless the runaway threshold has already been reached; the third and subsequent identical requests in the rolling five-minute window are suppressed as runaway requests. Zero disables the corresponding interval; the threshold has no effect when the runaway interval is zero. See [runaway automation protection](#runaway-automation-protection).

Zero days disables time-based expiration. A day is 24 hours; age is calculated from the stored timestamp. The Notification Log has both a time-based limit (unless disabled) and a size limit. The Diagnostic Log has only a size limit, with no time-based expiration or entry-count restriction. One MB equals 1,000,000 bytes. Space is allocated on demand. Reducing a limit may permanently delete older records.

Both logs rotate oldest records first under size pressure. Rotation may remove extra older records. Corrupted storage segments are isolated where possible so unaffected records remain available; damaged files may occupy additional space until cleared or removed. Housekeeping runs at startup, when eligible notification requests are processed (Notification Log), as diagnostic events are added (Diagnostic Log), when limits change and before downloading the selected log. Size limits also apply when records are written or updated. There is no scheduled cleanup task.

Select **Notification Log** or **Diagnostic Log** from Configure to open its own Download log and Clear log options. Each submenu includes Back to main menu.

| Operation | Behavior |
| --- | --- |
| Download notification log | UTF-8 TXT: `simple_notification_hub_notification_log.txt` |
| Download diagnostic log | UTF-8 TXT: `simple_notification_hub_diagnostic_log.txt` |
| Clear notification log | Confirmation required; permanently deletes Notification Log records and leaves Diagnostic Log and protection history intact |
| Clear diagnostic log | Confirmation required; permanently deletes Diagnostic Log records and leaves Notification Log and protection history intact |
| Remove integration | Confirmation through SNH removal option; deletes both logs, temporary files and protection history |

Both downloads perform housekeeping before preparing a consistent snapshot of the selected log. Only one download across both logs may be active at a time. A concurrent request is rejected until the active download completes or is cancelled. Links expire after five minutes; authenticated administrator access is required. Downloaded contents reflect the snapshot, not subsequent writes or receipt updates. Downloads require temporary free space for the selected log in addition to normal log storage; see [disk space and backups](limitations.md#disk-space-and-backups).

Previously downloaded files and backups are unaffected by clearing or removal. An active download uses its existing snapshot until completion, cancellation or integration unload. Native Home Assistant removal invokes the same deletion hook but may not display the SNH-specific warning. Complete uninstallation also requires removing the Marketplace package, restarting Home Assistant and checking for residual SNH files and action references. Reinstallation starts with empty logs and default settings. See the [user guide](user-guide.md#manage-the-logs) and [installation guide](installation.md#remove-the-integration).

## Log records

Both logs are local and persistent. Timestamps use Home Assistant local time with UTC offset (ISO 8601). Request IDs correlate related records. The originating automation or script is recorded when reliably identifiable. Records are exported in storage order (oldest segments first); simultaneous requests and clock changes may affect timestamp order.

### Notification Log

One record per successfully submitted destination contains the request ID and timestamp, source when available, notification entity, platform, transmitted title and message, submission status and receipt timestamp when available. Original untruncated text, warnings, failed submissions and suppressed requests are not included. A matching receipt updates the existing record; clearing or rotating the record prevents subsequent receipt updates from recreating it. Pending submissions abandoned by cancellation are finalized as interrupted failures; a successful result already outside the current time-based retention window is not added.

| Status | Meaning |
| --- | --- |
| `SUBMISSION_COMPLETED` | Submission returned without a reported error; device receipt is not confirmed. |
| `DEVICE_RECEIPT_CONFIRMED` | A matching Companion App receipt was recorded; display or reading is not confirmed. |

### Diagnostic Log

Each warning or error is stored once per event, with timestamp, severity, event identifier, relevant details, request ID, source, destination and platform when applicable. The log does not duplicate successful notification content. Original values are included for truncation warnings; the transmitted value can be derived from the documented truncation rules. If a single diagnostic value exceeds available capacity, its details are shortened to retain the event, with an explicit capacity marker. Failed storage operations are also reported to the HA system log when possible.

| Event | Severity | Details |
| --- | --- | --- |
| `TITLE_TRUNCATED` / `MESSAGE_TRUNCATED` | Warning | Original text of the affected field |
| `DUPLICATE_DESTINATION` | Warning | Duplicate entity ignored |
| `SUPPRESSED_DUPLICATE` | Warning | Identical request within the active duplicate interval; details include the interval in seconds |
| `SUPPRESSED_RUNAWAY` | Error | Configured runaway threshold reached; details include the active threshold and interval |
| `UNSUPPORTED_PARAMETER` | Warning | Unsupported input name |
| `INVALID_DESTINATION` | Error | Invalid or empty list item |
| `INVALID_REQUEST` | Error | Missing or invalid required input |
| `RESERVED_COMMAND` | Error | Rejected Companion App command |
| `SUBMISSION_FAILED` | Error | Reported destination resolution or submission error, including interrupted submission |
| `STORAGE_ERROR` | Error | Storage or download preparation failure |
| `INTERNAL_ERROR` | Error | Unexpected processing error; diagnostic details avoid arbitrary transport exception text |

A failed submission to one destination does not prevent submission to another. SNH does not return a response or attempt corrective actions. In case of storage failure, eligible submissions continue, but log records may be missing. See [limitations and considerations](limitations.md#submission-and-receipts).

## Log statuses

The two successful submission statuses are defined in [Notification Log](#notification-log). Warnings and failed or suppressed outcomes use the event identifiers in [Diagnostic Log](#diagnostic-log), not notification statuses. Receipt timestamps confirm Companion App processing only.

## User responsibilities

The user selects the content and recipients and maintains supported Companion App versions, notification permissions, available disk space and access security for Home Assistant, logs, downloads and backups. SNH does not screen notification content for security or privacy, identify PII or redact sensitive information. See [limitations and considerations](limitations.md#security-privacy-and-user-responsibility).
