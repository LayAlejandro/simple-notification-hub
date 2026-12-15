# Limitations and considerations

## Notification display

SNH submits a single-line title and a text message using the supported Companion App transport. The device's operating system controls the collapsed preview, expanded layout, notification permissions, display length, sounds and tap behavior. SNH cannot guarantee that a device displays the entire title or message or that tapping expands the notification. The project uses a conservative common text limit rather than a guaranteed native display length; see [action parameters](technical-reference.md#action-parameters).

SNH does not process HTML or Markdown. The Companion App may interpret formatting characters according to its own behavior, and composite emojis may be split when truncated. Use short plain-text content for consistent results. No links, custom sounds, action buttons, attachments or critical notification overrides are exposed. Special Companion App command messages are rejected; see [reserved commands](technical-reference.md#action-parameters).

## Submission and receipts

SNH requests a receipt on each submitted notification. It does not wait, poll, retry, impose receipt timeouts or guarantee receipt support on every device. A compatible Companion App may return `mobile_app_notification_received` when it processes a notification. A matching receipt is recorded asynchronously if its log record still exists; otherwise it is ignored. Missing receipts do not indicate failed delivery. A receipt does not establish that the device displayed the message or that a person read it.

Home Assistant controls the existing local and cloud notification transports, including its own fallback behavior, transmission timeouts and provider restrictions. Devices that are powered off, disconnected, restricted by their operating system or unable to reach Home Assistant may not return receipts. SNH does not monitor device availability. Some provider errors may not be visible to SNH. See [log statuses](technical-reference.md#log-statuses).

The initial release targets the supported versions listed in the [installation guide](installation.md#requirements). End-to-end compatibility is not certified. Users are responsible for keeping their Home Assistant and Companion Apps updated.

## Calling automations and runaway protection

SNH records submission errors; it does not handle or correct them. The calling automation must not assume a response, delivery confirmation or successful notification. Perform essential operations before invoking SNH. For example, stop a pump and reset its timer before submitting the notification. Errors reported by Home Assistant before the action runs are outside SNH's control. If local logging fails, SNH still attempts eligible submissions and reports the logging problem to the Home Assistant system log.

Identical requests may be suppressed by [runaway automation protection](technical-reference.md#runaway-automation-protection). Take this into account when designing recurring alerts. SNH does not decide whether an event is important, select recipients, translate text, schedule notifications or analyze the automation that generates them. It is not intended to be a sole life-safety notification mechanism.

## Security, privacy and user responsibility

The user is solely responsible for the text and recipients submitted through Simple Notification Hub. SNH does not perform security or privacy checks on the notification content, identify personally identifiable information (PII), censor, anonymize, blank out, redact or delete sensitive information from that content. Normal input validation, length limits and rejection of reserved device commands are technical requirements, not security screening of the message.

Original notification content, including information that is truncated before submission, is retained locally according to the configured log limits. The existing Home Assistant notification mechanisms transmit the prepared text. Users are responsible for the appropriateness of the information they send and for securing their Home Assistant installation, notification permissions, logs, downloaded copies and backups. SNH does not add telemetry or an independent cloud service. Log download requires an authenticated Home Assistant administrator; the short-lived signed download link should not be shared.

## Disk space and backups

The configured log size is a maximum, not preallocated storage. Ensure sufficient free disk space for local log segments, SQLite transaction files, the recent protection history, and temporary TXT export snapshots. A download may require additional disk space comparable to or larger than the retained records and may temporarily delay log writes while the snapshot is prepared. Very large individual records that cannot fit in the configured storage capacity cannot be retained; SNH reports the storage problem and continues eligible submissions. File-system errors can prevent complete logging or deletion.

Home Assistant backups may include SNH's local data and can grow with the log. Retention cleanup occurs on the events documented in the [technical reference](technical-reference.md#log-records), not continuously. Clearing or removing the log does not delete copies already downloaded or retained in backups. Removing the integration deletes its local log and protection history; download records first.
