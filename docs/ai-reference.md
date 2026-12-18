# Simple Notification Hub (SNH) - AI reference

Version: v.0.4.0 (Chismocita)
Audience: AI systems assisting with Home Assistant automations, scripts and SNH configuration
AI compatibility: Generic; independent of AI provider or model
Scope: Current public functionality only. Do not assume undocumented inputs or capabilities.

## Purpose

- Submit text notifications through a single Home Assistant action for Android, iOS and iPadOS Companion App devices.
- Maintain independent, persistent Notification and Diagnostic Logs.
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
  - Empty or non-string list item: Ignore and record an error in the Diagnostic Log
  - Platform selection: Automatic
  - Entity identifiers: Use actual entity IDs from the user's installation
- `data.title`
  - Required: Yes
  - Type: String
  - Maximum transmitted length: 40 Unicode code points
  - Missing, non-string, empty or whitespace-only value: Cancel submission and log the issue
  - Multiline: Not supported; line separators cancel submission
  - Excess length: First 39 code points followed by `…`
  - Truncation: Transmitted value: Notification Log after successful submission; original value: Diagnostic Log warning
- `data.message`
  - Required: Yes
  - Type: String
  - Maximum transmitted length: 160 Unicode code points
  - Missing, non-string, empty or whitespace-only value: Cancel submission and log the issue
  - Multiline: Supported
  - Excess length: First 159 code points followed by `…`
  - Truncation: Transmitted value: Notification Log after successful submission; original value: Diagnostic Log warning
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

Unsupported inputs (if supplied as extra fields, ignore and record the field name as a diagnostic warning):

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
- Rejected prefixes: `command_`, `kiosk_`
- Rejected exact strings:
  - `request_location_update`
  - `clear_badge`
  - `clear_notification`
  - `update_complications`
  - `update_widgets`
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
- Identical request within the configured duplicate protection interval (if enabled):
  - Action: Suppress submission
  - Status: `SUPPRESSED_DUPLICATE`
  - Log severity: Warning
- Configured runaway threshold reached within the rolling runaway protection interval (if enabled):
  - Action: Suppress submission
  - Status: `SUPPRESSED_RUNAWAY`
  - Log severity: Error

Window behavior:

- Both windows are rolling; not fixed clock intervals.
- Runaway protection takes precedence.
- Suppressed requests count toward both windows.
- The current request counts toward the runaway threshold.
- A request exactly as old as the corresponding interval is outside that window.
- Invalid or unsupported destinations and cancelled requests do not reserve a send slot.
- Protection history:
  - Retained window: Up to 60 minutes, regardless of configured intervals
  - Retained requests: Enough recent requests to evaluate all supported thresholds
  - When protections are disabled: Valid requests continue to contribute to history
  - Expired requests: Never counted; expired history removed during startup, request processing and configuration changes
  - Persistence: Across restarts when storage is available
- If history cannot be written: Best-effort in-memory protection continues; reconcile recent reservations when storage recovers.
- Clearing either log does not reset protection history.
- Configuration: See Configuration and log management.
- Settings changes: Apply to subsequent evaluations when saved; no restart or history reset required.

## Notification Log

- Purpose: Record successfully submitted notifications only
- Storage: Local and persistent
- Record scope: One per successfully submitted destination
- Timestamp: Home Assistant local time with UTC offset (ISO 8601)
- Record order: Oldest stored records first (by storage order); concurrent requests and clock changes may affect timestamp order
- Fields:
  - Request ID and timestamp
  - Source automation or script: When reliably identifiable
  - Destination entity
  - Platform
  - Transmitted title: Up to 40 Unicode code points
  - Transmitted message: Up to 160 Unicode code points
  - Status
  - Receipt timestamp: When a matching receipt is available
- Status:
  - `SUBMISSION_COMPLETED`
    - Meaning: Submission returned without a reported error; device receipt is not confirmed
  - `DEVICE_RECEIPT_CONFIRMED`
    - Meaning: Matching Companion App receipt recorded; display or reading is not confirmed
- Delayed submission failure:
  - Unconfirmed record: Removed from Notification Log
  - Receipt-confirmed record: Retained
  - Error: Recorded in Diagnostic Log
- Original untruncated content, warnings, failed and suppressed submissions: Diagnostic Log only
- Receipt after record removal: Ignored; record not recreated
- Pending submission abandoned by cancellation: Finalized as an interrupted failure
- Successful result outside current time-based retention: Not added
- Storage failure: Eligible submissions continue; storage error recorded in Diagnostic Log when available and HA system log; notification record may be missing

## Diagnostic Log

- Purpose: Record warnings and errors
- Storage: Local and persistent
- Record scope: One per diagnostic event
- Timestamp: Home Assistant local time with UTC offset (ISO 8601)
- Record fields:
  - Timestamp
  - Severity: `WARNING` or `ERROR`
  - Event identifier
  - Details: Relevant information for the event
  - Request ID: When available
  - Source: When reliably identifiable
  - Destination and platform: When applicable
- Diagnostic events:
  - `TITLE_TRUNCATED`
    - Severity: Warning
    - Details: Original title
  - `MESSAGE_TRUNCATED`
    - Severity: Warning
    - Details: Original message
  - `DUPLICATE_DESTINATION`
    - Severity: Warning
    - Details: Duplicate entity ignored
  - `SUPPRESSED_DUPLICATE`
    - Severity: Warning
    - Details: Identical request within active duplicate interval; includes interval in seconds
  - `SUPPRESSED_RUNAWAY`
    - Severity: Error
    - Details: Active runaway threshold and interval in seconds
  - `UNSUPPORTED_PARAMETER`
    - Severity: Warning
    - Details: Unsupported field name
  - `INVALID_DESTINATION`
    - Severity: Error
    - Details: Invalid or empty destination list item
  - `INVALID_REQUEST`
    - Severity: Error
    - Details: Missing or invalid required input
  - `RESERVED_COMMAND`
    - Severity: Error
    - Details: Rejected Companion App command
  - `SUBMISSION_FAILED`
    - Severity: Error
    - Details: Destination resolution or submission error, including interrupted submission
  - `STORAGE_ERROR`
    - Severity: Error
    - Details: Storage or download preparation failure
  - `INTERNAL_ERROR`
    - Severity: Error
    - Details: Unexpected processing error; arbitrary transport exception text excluded
- Original truncated field text: Recorded once per affected field; transmitted value can be derived from truncation rules
- Oversized diagnostic details: Shortened with a capacity marker if a single entry cannot fit
- Corrective action: None

## Configuration and log management

Location: Settings > Devices & services > Simple Notification Hub > Configure
Access: Administrator account required

Settings:

- Initial setup: All six settings below
- Subsequent configuration:
  - Log settings: Three log settings
  - Automation protection settings: Three protection settings
  - Saving either group preserves the other group

- Notification Log retention (days)
  - Type: Whole number
  - Default: 7
  - Minimum: 0
  - Maximum: 366
  - Unit: 24-hour days
  - Zero: Disable time-based expiration
- Maximum Notification Log size (MB)
  - Type: Whole number
  - Default: 50
  - Minimum: 10
  - Maximum: 250
- Maximum Diagnostic Log size (MB)
  - Type: Whole number
  - Default: 10
  - Minimum: 1
  - Maximum: 50
- Duplicate protection interval (seconds)
  - Type: Whole number
  - Default: 60
  - Minimum: 0
  - Maximum: 600
  - Zero: Disable duplicate protection independently
- Runaway protection interval (minutes)
  - Type: Whole number
  - Default: 5
  - Minimum: 0
  - Maximum: 60
  - Zero: Disable runaway protection independently
- Runaway protection threshold (requests)
  - Type: Whole number
  - Default: 3
  - Minimum: 2
  - Maximum: 20
  - Meaning: Request number at which suppression starts, including current request
  - Default behavior: Third and later identical requests within the rolling five-minute window are suppressed
  - If runaway interval is zero: Threshold has no effect
- Storage unit: 1 MB = 1,000,000 bytes
- Allocation: On demand; not reserved disk space

Retention behavior:

- Notification Log: Configured age and size limits; age disabled when retention is zero
- Diagnostic Log:
  - Time-based expiration: None
  - Entry-count limit: None
  - Size-based rotation: Oldest entries first
- Both logs:
  - Size limits: Always apply
  - Capacity pressure: Oldest records discarded first; additional older records may be removed
  - Housekeeping: Startup, configuration changes, before download of selected log; notification processing for Notification Log, diagnostic event insertion for Diagnostic Log
  - Size enforcement: Also applies on record writes and updates
  - Reducing limits: May permanently delete older records
  - Corrupted storage: Isolated where possible; damaged files can require additional space
- Storage limits exclude temporary downloads, protection history, database transaction overhead and isolated damaged files

Management operations:

- Notification Log submenu:
  - Download log
  - Clear log
  - Back to main menu
- Diagnostic Log submenu:
  - Download log
  - Clear log
  - Back to main menu
- Download notification log
  - Filename: `simple_notification_hub_notification_log.txt`
- Download diagnostic log
  - Filename: `simple_notification_hub_diagnostic_log.txt`
- Both downloads:
  - Format: UTF-8 TXT
  - Link expiration: 5 minutes
  - Access: Authenticated administrator; do not share the signed link
  - Housekeeping: Before snapshot preparation
  - Contents: Consistent snapshot after housekeeping; clearing the live log does not erase an already prepared snapshot
  - Concurrent downloads: Only one active across both logs; additional requests rejected until completion or cancellation
  - Temporary space: Additional free disk space for a copy of selected log
- Clear notification log
  - Confirmation: Required
  - Effect: Permanently remove Notification Log records; Diagnostic Log and protection history preserved
- Clear diagnostic log
  - Confirmation: Required
  - Effect: Permanently remove Diagnostic Log records; Notification Log and protection history preserved
- Remove integration
  - Confirmation: Required through SNH removal option
  - Effect: Permanently remove both logs, temporary data and protection history
  - Downloaded copies and backups: Unaffected
  - Reinstallation: Empty logs and default settings
  - Native removal: Same deletion behavior; SNH-specific warning may not appear
  - Download any required records before removal
  - Full uninstallation:
    - Replace or remove calls to `simple_notification_hub.send` in dependent automations and scripts.
    - Remove the integration configuration entry.
    - Uninstall the Marketplace package separately if not already uninstalled.
    - Restart Home Assistant.
    - Verify configuration entry, package and action are absent.
    - If residual files remain after a removal error: Remove only `custom_components/simple_notification_hub/` and `.storage/simple_notification_hub/` within the configuration directory after confirming removal; restart if residual files were removed.
    - Do not manually edit shared Home Assistant storage or Marketplace metadata.
  - User-authored automations and scripts: Not deleted automatically
  - Clean reinstallation: Complete removal and restart before reinstalling; not required for normal supported updates

Polling:

- Initial configuration: Disabled
- User preference: Can be changed after configuration; preserved on restart and update
- Effect on SNH functionality: None

## User responsibilities

- Select appropriate notification recipients and content.
- Maintain supported Companion App versions and notification permissions.
- Allow sufficient disk space for both logs, temporary downloads, protection history and backups.
- Secure access to logs, downloads, backups and the Home Assistant installation.
- SNH does not perform security or privacy screening of notification content, identify PII or redact sensitive information.

## Usage documentation

- [Installation and configuration](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/installation.md)
- [User guide](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/user-guide.md)
- [Technical reference](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/technical-reference.md)
- [Limitations and considerations](https://github.com/LayAlejandro/simple-notification-hub/blob/main/docs/limitations.md)
