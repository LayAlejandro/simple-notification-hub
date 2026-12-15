<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/simple_notification_hub/brand/dark_logo.png">
  <img src="custom_components/simple_notification_hub/brand/logo.png" alt="Simple Notification Hub" width="420">
</picture>

# Simple Notification Hub

Cross-platform notifications with integrated logging for Home Assistant.

Simple Notification Hub (SNH) provides a common action for sending native text notifications to Android, iOS and iPadOS devices through the Home Assistant Companion App. It keeps an independent, persistent notification log so users can trace the activity of their automations and scripts.

## Features

- One notification action for all supported mobile platforms.
- Explicit selection of one or more Companion App notification entities.
- Unicode text, multiline messages and automatic length adjustment.
- Independent destination results and best-effort asynchronous receipt recording.
- Duplicate notification and runaway automation protection.
- Configurable log retention and storage limits with automatic rotation.
- Downloadable text log and log management through the integration configuration.
- Local storage with no additional account, service or Python package.

## Installation

Install SNH as a custom integration repository through Home Assistant Marketplace, then add the integration in Settings > Devices & services. See the [installation guide](docs/installation.md) for the complete procedure and supported versions.

## Quick example

```yaml
action: simple_notification_hub.send
target:
  entity_id: notify.your_phone
data:
  title: "Garage door open"
  message: "The garage door remains open.\nDuration: 15 minutes"
```

Replace the example notification entity with an actual Companion App notification entity from your installation. The example content is illustrative.

## Documentation

- [Installation and configuration](docs/installation.md)
- [User guide](docs/user-guide.md)
- [Technical reference](docs/technical-reference.md)
- [Limitations and considerations](docs/limitations.md)
- [Developer guide](docs/developer-guide.md)
- [Changelog](CHANGELOG.md)

## License and support

The software is licensed under [GPLv3](LICENSE). The artwork is licensed under [CC BY-SA 4.0](branding/LICENSE.md). Report issues through the [GitHub issue tracker](https://github.com/LayAlejandro/simple-notification-hub/issues).

If you find SNH useful, voluntary donations are welcome through [Buy Me a Coffee](https://buymeacoffee.com/TheBigOgre). All functionality is available without a donation.

<sub>This integration was developed with the assistance of artificial intelligence (AI).</sub>
