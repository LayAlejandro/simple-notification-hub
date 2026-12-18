# Limitations and considerations

## Notification display

SNH submits a single-line title and a text message using the supported Companion App transport. The device's operating system controls the collapsed preview, expanded layout, notification permissions, display length, sounds and tap behavior. SNH cannot guarantee that a device displays the entire title or message or that tapping expands the notification. The project uses a conservative common text limit rather than a guaranteed native display length; see [action parameters](technical-reference.md#action-parameters).

SNH does not process HTML or Markdown. The Companion App may interpret formatting characters according to its own behavior, and composite emojis may be split when truncated. Use short plain-text content for consistent results. No links, custom sounds, action buttons, attachments or critical notification overrides are exposed. Special Companion App command messages are rejected; see [reserved commands](technical-reference.md#reserved-commands).

## Submission and receipts

SNH requests a receipt on each submitted notification. It does not wait, poll, retry, impose receipt timeouts or guarantee receipt support on every device. A compatible Companion App may return `mobile_app_notification_received` when it processes a notification. A matching receipt is recorded asynchronously if its log record still exists; otherwise it is ignored. Missing receipts do not indicate failed delivery. A receipt does not establish that the device displayed the message or that a person read it.

Home Assistant controls the existing local and cloud notification transports, including its own fallback behavior, transmission timeouts and provider restrictions. Devices that are powered off, disconnected, restricted by their operating system or unable to reach Home Assistant may not return receipts. SNH does not monitor device availability. Some provider errors may not be visible to SNH. See [log statuses](technical-reference.md#log-statuses).

SNH targets the supported versions listed in the [installation guide](installation.md#requirements). End-to-end compatibility is not certified. Users are responsible for keeping their Home Assistant and Companion Apps updated.

## Calling automations and runaway protection

SNH records submission errors; it does not handle or correct them. The calling automation must not assume a response, delivery confirmation or successful notification. Perform essential operations before invoking SNH. For example, stop a pump and reset its timer before submitting the notification. Errors reported by Home Assistant before the action runs are outside SNH's control. If local logging fails, SNH still attempts eligible submissions and reports the logging problem to the Diagnostic Log when available and the Home Assistant system log.

Identical requests may be suppressed by [runaway automation protection](technical-reference.md#runaway-automation-protection). Take the configured intervals and threshold into account when designing recurring alerts. Either protection can be disabled independently. Disabling protection does not clear recent history; re-enabling it can immediately suppress matching requests. Disabling protections may allow repeated notifications to be submitted without suppression. SNH does not decide whether an event is important, select recipients, translate text, schedule notifications or analyze the automation that generates them. It is not intended to be a sole life-safety notification mechanism.

## Security, privacy and user responsibility

The user is solely responsible for the text and recipients submitted through Simple Notification Hub. SNH does not perform security or privacy checks on the notification content, identify personally identifiable information (PII), censor, anonymize, blank out, redact or delete sensitive information from that content. Normal input validation, length limits and rejection of reserved device commands are technical requirements, not security screening of the message.

Transmitted text is retained in the Notification Log; original values of truncated fields and relevant warning or error details are retained in the Diagnostic Log, subject to the configured log limits. The existing Home Assistant notification mechanisms transmit the prepared text. Users are responsible for the appropriateness of the information they send and for securing their Home Assistant installation, notification permissions, logs, downloaded copies and backups. SNH does not add telemetry or an independent cloud service. Diagnostic error reporting avoids arbitrary transport exception text, but diagnostic records can still contain user-supplied sensitive content. Log download requires an authenticated Home Assistant administrator; the short-lived signed download link should not be shared.

## Disk space and backups

The configured sizes are maximums, not preallocated storage. Both logs use local storage and rotate oldest records first. Downloads run housekeeping and then prepare a consistent copy of the selected log, requiring additional free space approximately equal to its retained size. Copy preparation can briefly delay access to that log; conversion and streaming use the copy. Only one download can run at a time. The server does not need another complete TXT file.

| Storage requirement | Default settings | Maximum settings |
| --- | ---: | ---: |
| Combined active log capacity | 60 MB | 300 MB |
| Largest temporary download copy | 50 MB | 250 MB |
| Combined estimate | 110 MB | 550 MB |

Allow additional space for database transaction overhead, recent protection history, backups and any isolated damaged files. A single unusually large diagnostic value may be shortened if it cannot fit its configured log capacity. File-system failures can prevent complete logging, rotation, downloads or deletion. Interrupted or failed downloads release the download slot; temporary files that cannot be deleted may remain until a successful cleanup or manual removal. SNH does not guarantee notification delivery or uninterrupted storage.

Home Assistant backups may include SNH's local data and can grow with the logs. Retention cleanup runs on the events documented in the [technical reference](technical-reference.md#configuration-and-log-management), not continuously. Clearing or removing logs does not delete copies already downloaded or retained in backups. Removing the integration deletes both local logs and protection history when local storage is accessible; download records first. Follow the [complete uninstallation procedure](installation.md#remove-the-integration) to verify package removal and address residual files.
