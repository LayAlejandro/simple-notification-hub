# Simple Notification Hub — AI reference

Applies to: **v.0.1.0 (Chismocita), pre-release**. This is a generic, model-independent reference for AI systems assisting users with Home Assistant automations, scripts and SNH configuration.

## Purpose and requirements

Simple Notification Hub (SNH) provides one cross-platform text notification action for Home Assistant and maintains an independent, persistent notification log. The calling automation or script determines the recipients, content, language, timing and conditions.

| Component | Minimum supported version |
| --- | --- |
| Home Assistant Core | 2026.12.0 |
| Android Companion App | 2026.11.1 |
| iOS Companion App | 2026.12.0 |
| iPadOS Companion App | 2026.12.0 |

Install and configure SNH through Home Assistant Marketplace and Settings > Devices & services. SNH supports a single configured instance. Each recipient needs an enabled Mobile App `notify` entity, a registered Companion App and notification permissions. Use the actual entity IDs from the user's installation; do not assume their names. SNH does not check Companion App versions. See [installation and configuration](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/installation.md).

## Public action

Action: `simple_notification_hub.send`

| Field | Location | Type | Required | Accepted value |
| --- | --- | --- | --- | --- |
| `entity_id` | `target` (or `data`) | String or list of strings | Yes | One or more explicit Mobile App `notify` entity IDs |
| `title` | `data` | String | Yes | Nonblank, single-line Unicode text |
| `message` | `data` | String | Yes | Nonblank Unicode text; line breaks allowed |

Only these inputs are part of the supported interface. Select notification entities, not persons, device trackers, devices, areas or groups. SNH identifies the destination platform automatically. Home Assistant resolves templates before calling SNH.

Action response: **None.** Do not specify `response_variable` or assume a successful submission or a device receipt. Perform essential automation actions before sending notifications. SNH records errors rather than correcting them or retrying submissions; Home Assistant may reject malformed calls before SNH receives them.

## Examples

Single destination, multiline text and quotation marks:

```yaml
action: simple_notification_hub.send
target:
  entity_id: notify.your_phone
data:
  title: "Garage door open"
  message: "The sensor reports \"OPEN\".\nDuration: 15 minutes"
```

Multiple destinations with a Home Assistant template:

```yaml
action: simple_notification_hub.send
target:
  entity_id:
    - notify.your_phone
    - notify.your_ipad
data:
  title: "Water level warning"
  message: "Current level: {{ states('sensor.water_level') }}%\nMinimum level: 20%"
```

Use actual notification and sensor entity IDs supplied by the user. Embed an action in an automation or script using Home Assistant's normal action-list syntax.

## Text composition and validation

| Property | Title | Message |
| --- | --- | --- |
| Maximum transmitted length | 40 Unicode code points | 160 Unicode code points |
| Line breaks | Not allowed | Allowed |
| Excess length | First 39 code points plus `…` | First 159 code points plus `…` |

Count decoded Unicode code points, not UTF-8 bytes or displayed glyphs. YAML structural indentation and surrounding quotation marks do not count. Use double-quoted YAML strings for predictable formatting. Intentional spaces and decoded line breaks count. Other valid YAML string styles and the visual action editor also work.

| Double-quoted YAML content | Decoded result | Code points |
| --- | --- | ---: |
| `\n` | Line break | 1 |
| `\t` | Horizontal tab | 1 |
| `\"` | Double quote | 1 |
| `'` | Single quote | 1 |
| `\\` | Backslash | 1 |
| `\\n` | Literal backslash and n | 2 |
| `😀` | Smiling face | 1 |
| `⚠️` | Warning emoji | 2 |

Accents, symbols and emojis can appear directly in text. Composite emojis may contain multiple code points and can be split by truncation. The original content and prepared text are logged when they differ. The Companion App and operating system control final rendering and expansion; full visible text is not guaranteed.

Missing or blank required text, a title containing a line separator, no recipients, or a reserved notification command cancels submission and is logged when the request reaches SNH. Invalid individual targets fail independently when other valid targets are supplied.

Use human-readable text only. SNH rejects messages beginning with `command_` and the exact reserved values `request_location_update`, `clear_badge`, `clear_notification`, `update_complications`, `update_widgets`, `kiosk_show_screensaver`, `remove_channel` and `TTS`. The same restriction applies to the prepared message. Send Companion App commands through the appropriate native Home Assistant notification action instead.

## Duplicate and runaway automation protection

An identical notification is defined by the original title, original message and destination notification entity. Comparison is case-sensitive for text and includes whitespace. Protection is independent for each destination, regardless of the originating automation or script.

| Condition | Observable behavior |
| --- | --- |
| Duplicate destination in one request | Ignore additional occurrences and log a warning. |
| Identical request in preceding 60 seconds | Suppress submission and log a warning. |
| Third or subsequent identical request within a rolling 300-second window | Suppress submission and log an error. |

The five-minute rule takes precedence. Suppressed requests count toward both windows. The current request counts toward the five-minute limit. A request exactly 60 or 300 seconds old is outside the corresponding window. Invalid or unsupported destinations and cancelled requests do not reserve a send slot. Recent protection history persists across restarts when storage is available and is not reset by clearing the notification log. These protection intervals are fixed for this version.

## Submission and receipt behavior

Each valid, unsuppressed destination is processed independently. SNH requests a receipt automatically and records matching receipt events asynchronously while the corresponding record exists. It does not wait for receipts or impose a receipt timeout. A missing receipt does not indicate failure; a receipt received after removal of its log record is ignored. Receipt availability depends on the Companion App and transport. A receipt does not establish display or reading.

| Log status | Meaning |
| --- | --- |
| `SUBMISSION_COMPLETED` | Submission returned without a reported error; device receipt is not confirmed. |
| `DEVICE_RECEIPT_CONFIRMED` | A matching Companion App receipt is recorded; display or reading is not confirmed. |
| `SUBMISSION_FAILED` | Submission could not be performed or reported an error. |
| `SUBMISSION_PENDING` | Submission has not completed. |
| `SUBMISSION_INTERRUPTED` | Home Assistant stopped before a submission result was recorded. |
| `CANCELLED_INVALID_REQUEST` | Required notification information is missing or invalid. |
| `SUPPRESSED_DUPLICATE` | Identical request within the preceding 60 seconds. |
| `SUPPRESSED_RUNAWAY` | More than two identical requests within the rolling 300-second window. |
| `PARTIAL_FAILURE` | At least one destination failed; another has a different outcome (request summary). |
| `MIXED_OUTCOMES` | Destinations have different recorded outcomes (request summary). |

A matching receipt can update a previous submission status while preserving reported errors. Some underlying transport failures may not be visible to SNH. If log storage fails, SNH still attempts eligible submissions and reports the logging problem to the Home Assistant system log.

## Log configuration and management

Open Settings > Devices & services > Simple Notification Hub > Configure. An administrator account is required for configuration and log management.

| Setting | Default | Accepted values |
| --- | ---: | --- |
| Retention (hours) | 48 | Blank or a nonnegative whole number; zero or blank disables time-based expiration |
| Maximum log size (MB) | 1,000 | Whole numbers from 256 to 5,000 |

One MB equals 1,000,000 bytes. The size limit always applies. Storage grows as needed; the limit is not reserved disk space. Oldest records are discarded first under capacity pressure, potentially with a small number of extra records. Retention cleanup occurs at startup, notification processing and configuration changes. Reducing limits can permanently remove older records. Leave sufficient disk space for logs, temporary exports and backups.

- Download notification log: Exports the retained records as `simple_notification_hub_log.txt` (UTF-8). The link expires after five minutes. Downloading includes all currently retained records and does not trigger retention cleanup.
- Clear notification log: Requires confirmation and permanently removes retained records, but not recent runaway protection history.
- Remove integration: Permanently removes the local log and protection history. Download required records before removal. Downloaded copies and backups are unaffected.

The log includes Home Assistant local timestamps with UTC offset, request ID, original text, prepared text when different, destinations, outcomes, warnings, errors and matching receipt timestamps. The originating automation or script appears when reliably identifiable. Polling is disabled on initial configuration; changing the preference does not affect SNH functionality.

The user is responsible for the notification content, recipients and access to logs, downloads and backups. SNH does not screen notification content for security or privacy, identify PII or redact sensitive information. See [limitations and considerations](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/limitations.md).

## Usage documentation

- [User guide](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/user-guide.md): Notification composition, examples and log management.
- [Technical reference](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/technical-reference.md): Detailed action contract, protection rules and log statuses.
