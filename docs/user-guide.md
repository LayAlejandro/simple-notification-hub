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

All example notification entities and messages are illustrative. Replace them with the entities and content appropriate for your installation. Use the same action syntax for each supported platform.

## Compose text

Use double-quoted YAML strings and `\n` for line breaks. This avoids the need to manage the indentation of YAML multiline blocks. The YAML parser decodes the string before SNH receives it. Structural indentation and the surrounding quotation marks are not part of the text. Intentional spaces within the string count toward its length. Other valid YAML string styles and the visual action editor also work because SNH receives decoded text.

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

For example:

```yaml
title: "Alan's room"
message: "The sensor reports \"OPEN\".\nTemperature: 35°C"
```

The notification body contains two lines:

```text
The sensor reports "OPEN".
Temperature: 35°C
```

Use native Unicode text, including accented letters, symbols and emojis. Composite emojis can contain several Unicode code points even if they display as one symbol.

| Emoji | Code points |
| --- | ---: |
| 😀 🚨 🔋 🏠 💧 🔥 ✅ ❌ (each separately) | 1 |
| ⚠️ ❤️ 👍🏻 🇲🇽 (each separately) | 2 |
| 👨‍👩‍👧‍👦 | 7 |

The title is a single line. The message can contain line breaks. Each decoded newline and space counts as one code point. SNH applies the limits and ellipsis described in the [technical reference](technical-reference.md#action-parameters). The Companion App and operating system determine the final rendering and expansion behavior.

## Manage the notification log

Open **Settings > Devices & services > Simple Notification Hub > Configure**.

- **Download notification log:** Open the download link to save `simple_notification_hub_log.txt`. The link expires in five minutes; reopen the option to generate a new link. A download contains all records stored at the time the snapshot is prepared, including any expired records not yet removed. Downloading does not clean the log.
- **Clear notification log:** Confirm permanent deletion to remove all retained notification records. This does not reset the recent runaway protection history or delete previously downloaded copies.
- **Log settings:** Change retention or storage limits as needed. See [configuration](installation.md#configure-storage).

The log lists the request timestamp, original text, prepared text when truncated, notification destinations and individual submission outcomes. A matching device receipt adds its timestamp and updates the destination outcome. See the [status reference](technical-reference.md#log-statuses) for explanations.

Before building an automation that intentionally repeats notifications, review [runaway automation protection](technical-reference.md#runaway-automation-protection) and [limitations and considerations](limitations.md).
