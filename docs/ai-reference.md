# Simple Notification Hub (SNH) - AI reference

Version: v.0.1.1 (Chismocita)
Audience: AI systems assisting with Home Assistant automations, scripts and SNH configuration
AI compatibility: Generic; independent of AI provider or model
Scope: Current public functionality only. Do not assume undocumented inputs or capabilities.

## Purpose

- Submit text notifications through a single Home Assistant action for Android, iOS and iPadOS Companion App devices.
- Maintain an independent, persistent notification log.
- The calling automation or script determines content, language, recipients, timing and conditions.

## Requirements

- Home Assistant Core: 2026.12.0 or later
- Android Companion App: 2026.11.1 or later
- iOS Companion App: 2026.12.0 or later
- iPadOS Companion App: 2026.12.0 or later
- SNH: Installed through Home Assistant Marketplace and configured through Settings > Devices & services; one instance per Home Assistant installation
- Destinations: Enabled Mobile App notification entities with registered Companion Apps and notification permissions
- Companion App version checking: User responsibility; SNH does not check versions

## Notification action

Action: `simple_notification_hub.send`

Inputs:

- `target.entity_id`
  - Required: Yes
  - Type: Notification entity ID or list of notification entity IDs
  - Supported domain: `notify`
  - Supported integration: `mobile_app`
  - Minimum destinations: 1
  - Alternate location: `data.entity_id`
  - Duplicate destinations: Ignored and logged as a warning
  - Empty, missing or invalid destination collection, or no usable entity identifiers: Cancel submission and log the issue
  - Invalid individual destination: Record failure; process other eligible destinations independently
  - Entity ID normalization: Trim surrounding whitespace and convert to lowercase
  - Caller permission: Permission to control the selected entities required
  - Empty or non-string list item: Ignore and log a warning
  - Platform selection: Automatic
  - Entity identifiers: Use actual entity IDs from the user's installation
- `data.title`
  - Required: Yes
  - Type: String
  - Maximum transmitted length: 40 Unicode code points
  - Missing, non-string, empty or whitespace-only value: Cancel submission and log the issue
  - Multiline: Not supported; line separators cancel submission
  - Excess length: First 39 code points followed by `…`
  - Truncation: Original and prepared text recorded in the log; warning recorded
- `data.message`
  - Required: Yes
  - Type: String
  - Maximum transmitted length: 160 Unicode code points
  - Missing, non-string, empty or whitespace-only value: Cancel submission and log the issue
  - Multiline: Supported
  - Excess length: First 159 code points followed by `…`
  - Truncation: Original and prepared text recorded in the log; warning recorded
  - Reserved Companion App commands: Rejected and logged

Output: No action response.

- `response_variable`: Do not specify.
- Error handling: SNH records errors; it does not retry or perform corrective actions.
- Automation sequence: Perform essential actions before submitting notifications. Do not assume a response or successful delivery.
- Malformed Home Assistant action calls: Home Assistant may reject them before they reach SNH.
- Templates: Home Assistant resolves templates before SNH receives the inputs.

Delivery receipts:

- Requested: Automatically
- Processing: Asynchronous
- Receipt waiting and polling: None
- Receipt timeout: None
- Output location: Notification log only
- Missing receipt: Submission status remains unchanged
- Receipt after original record is removed: Ignored
- Availability: Depends on Companion App and notification transport
- Meaning: Receipt processing confirmed; display or reading is not confirmed

Unsupported inputs:

- URL
- Priority
- Attachments
- Action buttons
- Person entities
- Device tracker entities
- Device, area or group targets
- Provider-specific notification parameters

## Action examples

Single destination:

```yaml
action: simple_notification_hub.send
target:
  entity_id: notify.your_phone
data:
  title: "Garage door open"
  message: "The sensor reports \"OPEN\".\nDuration: 15 minutes"
```

Multiple destinations and a template:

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

## Text composition

- Format: Plain Unicode text
- HTML or Markdown processing: None
- Recommended YAML representation: Double-quoted strings
- Other valid YAML string styles and the visual action editor: Supported
- Length unit: Decoded Unicode code points, not UTF-8 bytes or displayed glyphs
- YAML structural indentation and surrounding quotation marks: Not counted
- Intentional spaces and decoded newlines: Counted
- Ellipsis (`…`): 1 code point; included in the transmitted length limit
- Composite emoji: May contain multiple code points and may be split by truncation
- Native rendering and expansion: Controlled by the Companion App and operating system; full visible text is not guaranteed

Double-quoted YAML escape sequences:

- `\n`: Newline; 1 code point
- `\t`: Horizontal tab; 1 code point
- `\"`: Double quotation mark; 1 code point
- `'`: Single quotation mark; 1 code point; no escaping required
- `\\`: Backslash; 1 code point
- `\\n`: Literal backslash followed by n; 2 code points
- `\u00B0`: Degree symbol (°); 1 code point
- `\u2026`: Ellipsis (…); 1 code point
- `\U0001F600`: 😀; 1 code point

Unicode examples (can be entered directly):

- `°`, `é`, `😀`, `🚨`, `🔋`, `🏠`, `💧`, `🔥`, `✅`, `❌`: 1 code point each
- `⚠️`, `❤️`, `👍🏻`, `🇲🇽`: 2 code points each
- `👨‍👩‍👧‍👦`: 7 code points

Reserved messages:

- Match: Exact string or prefix, case-sensitive
- Rejected prefix: `command_`
- Rejected exact strings:
  - `request_location_update`
  - `clear_badge`
  - `clear_notification`
  - `update_complications`
  - `update_widgets`
  - `kiosk_show_screensaver`
  - `remove_channel`
  - `TTS`
- Validation applies to both original and prepared message text.
- Use the appropriate native Home Assistant notification action for Companion App commands.

## Duplicate and runaway automation protection

Identity of an identical notification:

- Original title
- Original message
- Destination notification entity
- Text comparison: Case-sensitive; whitespace significant; before truncation
- Originating automation or script: Irrelevant to identity
- Scope: Independent for each destination

Rules:

- Duplicate destination in one request:
  - Action: Ignore additional occurrences
  - Log severity: Warning
- Identical request in preceding 60 seconds:
  - Action: Suppress submission
  - Status: `SUPPRESSED_DUPLICATE`
  - Log severity: Warning
- Third or subsequent identical request within a rolling 300-second window:
  - Action: Suppress submission
  - Status: `SUPPRESSED_RUNAWAY`
  - Log severity: Error

Window behavior:

- Both windows are rolling; not fixed clock intervals.
- The 300-second rule takes precedence.
- Suppressed requests count toward both windows.
- The current request counts toward the five-minute limit.
- A request exactly 60 or 300 seconds old is outside the corresponding window.
- Invalid or unsupported destinations and cancelled requests do not reserve a send slot.
- Protection history persists across restarts when storage is available.
- If history cannot be written: Best-effort in-memory protection continues.
- Clearing the log does not reset protection history.
- Configuration: Fixed intervals in this version.

## Notification log

- Storage: Local, independent and persistent
- Export format: UTF-8 TXT
- Record order: Chronological storage order; clock changes may affect timestamps
- Timestamp: Home Assistant local time with UTC offset
- Records include:
  - Request ID and timestamp
  - Home Assistant context ID
  - Originating automation or script, when reliably identifiable
  - Original title and message
  - Prepared title and message when different
  - Destination entities and available device names, platforms and identifiers
  - Submission outcomes, warnings and errors
  - Matching receipt timestamps
- Storage failure: SNH still attempts eligible submissions; the logging error is reported through the Home Assistant system log.

Destination and request statuses:

- `SUBMISSION_COMPLETED`: Submission returned without a reported error; device receipt is not confirmed.
- `DEVICE_RECEIPT_CONFIRMED`: A matching Companion App receipt is recorded; display or reading is not confirmed.
- `SUBMISSION_FAILED`: Submission could not be performed or reported an error.
- `SUBMISSION_PENDING`: Submission has not completed.
- `SUBMISSION_INTERRUPTED`: Home Assistant stopped before a submission result was recorded.
- `CANCELLED_INVALID_REQUEST`: Required notification information is missing or invalid.
- `SUPPRESSED_DUPLICATE`: Identical request within the preceding 60 seconds.
- `SUPPRESSED_RUNAWAY`: More than two identical requests within the rolling 300-second window.
- `PARTIAL_FAILURE`: At least one destination failed; another has a different outcome (request summary).
- `MIXED_OUTCOMES`: Destinations have different recorded outcomes (request summary).

A matching receipt can update a previous submission status while preserving reported errors. Some transport failures may not be visible to SNH.

## Configuration and log management

Location: Settings > Devices & services > Simple Notification Hub > Configure

Access: Administrator account required for configuration and log management

Settings:

- Retention (hours)
  - Type: Nonnegative whole number or blank
  - Default: 48
  - Minimum: 0
  - Zero or blank: Disable time-based expiration
  - Maximum: No configured upper input limit
- Maximum log size (MB)
  - Type: Whole number
  - Default: 1000
  - Minimum: 256
  - Maximum: 5000
  - Unit: 1 MB = 1,000,000 bytes
  - Allocation: On demand; not reserved disk space

Retention behavior:

- Size limit: Always applies, including indefinite retention
- Capacity pressure: Oldest records discarded first; a small number of extra records may be removed
- Time-based cleanup: Startup, notification processing and configuration changes
- Size enforcement: Also applies to result and receipt updates as necessary
- Storage limit excludes protection history and temporary exports
- Download-triggered cleanup: None
- Reducing limits: May permanently delete older records

Management operations:

- Download notification log
  - Filename: `simple_notification_hub_log.txt`
  - Contents: All records currently retained, including expired records not yet removed
  - Link expiration: 5 minutes
  - Retention cleanup: None
  - Access: Authenticated administrator; do not share the signed link
- Clear notification log
  - Confirmation: Required
  - Effect: Permanently remove retained records
  - Runaway protection history: Preserved
- Remove integration
  - Confirmation: Required through the SNH removal option
  - Effect: Permanently remove local log and protection history
  - Downloaded copies and backups: Unaffected
  - Reinstallation: Empty log and default settings
  - Native removal: Same deletion behavior; SNH-specific warning may not appear
  - Download any required records before removal.

Polling:

- Initial configuration: Disabled
- User preference: Can be changed after configuration; preserved on restart and update
- Effect on SNH functionality: None

## User responsibilities

- Select appropriate notification recipients and content.
- Maintain supported Companion App versions and notification permissions.
- Allow sufficient disk space for logs, temporary exports and backups.
- Log capacity: Very large records that cannot fit may not be retained; eligible submissions continue.
- Secure access to logs, downloads, backups and the Home Assistant installation.
- SNH does not perform security or privacy screening of notification content, identify PII, or redact sensitive information.

## Usage documentation

- [Installation and configuration](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/installation.md)
- [User guide](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/user-guide.md)
- [Technical reference](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/technical-reference.md)
- [Limitations and considerations](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/limitations.md)
