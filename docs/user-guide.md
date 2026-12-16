# User guide

## Send a notification

Use the `simple_notification_hub.send` action in an automation, script or Developer tools > Actions. Select one or more Mobile App notification entities, enter a title and a message, and run the action. Select the notification entity, not a person, device tracker, area or group. The calling automation determines the recipients and content.

```yaml
action: simple_notification_hub.send
target:
  entity_id:
    - notify.your_phone
    - notify.your_ipad
data:
  title: "Water level warning"
  message: "Current level: 15%\nMinimum level: 20%"
```

## Compose text

Use double-quoted YAML strings and `\n` for line breaks. This avoids the need to manage the indentation of YAML multiline blocks. The YAML parser decodes the string before SNH receives it. Structural indentation and the surrounding quotation marks are not part of the text. Intentional spaces within the string count toward its length. Other valid YAML string styles and the visual action editor also work because SNH receives decoded text.

For example:

```yaml
title: "Children's room"
message: "The sensor reports \"OPEN\".\nTemperature: 35°C"
```

The notification body contains two lines:

```text
The sensor reports "OPEN".
Temperature: 35°C
```

Use native Unicode text, including accented letters, symbols and emojis. Composite emojis can contain several Unicode code points even if they display as one symbol.

Use short, single-line titles and multiline messages as needed. See the [text composition reference](technical-reference.md#text-composition) for escape sequences, emoji counts and truncation rules.

## Manage the logs

Open **Settings > Devices & services > Simple Notification Hub > Configure**.

- **Download notification log:** Save `simple_notification_hub_notification_log.txt` to inspect successfully submitted text and receipt status.
- **Download diagnostic log:** Save `simple_notification_hub_diagnostic_log.txt` to inspect recent warnings and errors, including original text from truncated fields.
- **Clear notification log:** Confirm permanent deletion of the Notification Log.
- **Clear diagnostic log:** Confirm permanent deletion of the Diagnostic Log.
- **Log settings:** Change the Notification Log retention and either storage limit. See [configuration](installation.md#configure-storage).

Both download links expire after five minutes; reopen the option to obtain a new link. Housekeeping runs before preparing the selected log's snapshot. Only one download can run at a time; wait for the active download to finish before requesting another. Additional temporary disk space is required.

Clearing either log leaves the other log and recent runaway protection history intact. Previously downloaded files are unaffected.

Use the request ID to correlate a submitted notification with related diagnostic events. See the [log reference](technical-reference.md#log-records) for record fields and meanings. Before building automations that intentionally repeat notifications, review [runaway automation protection](technical-reference.md#runaway-automation-protection).
