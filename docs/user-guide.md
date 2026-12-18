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

- **Notification Log:** Open its submenu and select **Download log** to save `simple_notification_hub_notification_log.txt`, or **Clear log** to confirm permanent deletion of Notification Log records.
- **Diagnostic Log:** Open its submenu and select **Download log** to save `simple_notification_hub_diagnostic_log.txt`, or **Clear log** to confirm permanent deletion of Diagnostic Log records.
- **Log settings:** Change the Notification Log retention and either storage limit. See [configuration](installation.md#configure-storage).
- **Automation protection settings:** Change the duplicate interval, runaway interval and runaway threshold. See [protection configuration](installation.md#configure-automation-protection).

Both log submenus have a **Back to main menu** option.

Both download links expire after five minutes; reopen the option to obtain a new link. Housekeeping runs before preparing the selected log's snapshot. Only one download can run at a time; wait for the active download to finish before requesting another. Additional temporary disk space is required.

Clearing either log leaves the other log and recent runaway protection history intact. Previously downloaded files are unaffected. An active download retains the records in its prepared snapshot even if the live log is cleared.

Use the request ID to correlate a submitted notification with related diagnostic events. See the [log reference](technical-reference.md#log-records) for record fields and meanings. Before building automations that intentionally repeat notifications, review [runaway automation protection](technical-reference.md#runaway-automation-protection).


## Configure automation protection

Use **Configure > Automation protection settings**. The defaults suppress identical requests within 60 seconds and suppress the third or subsequent identical request within a rolling five-minute window. Adjust the duplicate interval (0–600 seconds), runaway interval (0–60 minutes) and runaway threshold (2–20 requests) for your automations. Set either interval to zero to disable it independently. The runaway rule takes precedence when both apply. Settings are applied when saved; recent valid requests continue to count even when protection was disabled. Review [the detailed rules](technical-reference.md#runaway-automation-protection) before changing settings for recurring notifications.

## Uninstall SNH

Follow the [complete uninstallation procedure](installation.md#remove-the-integration) to remove the configuration, local data and Marketplace package, and restart Home Assistant. Review automations and scripts that call SNH before removing it.
