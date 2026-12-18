<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/simple_notification_hub/brand/dark_logo.png">
  <img src="custom_components/simple_notification_hub/brand/logo.png" alt="Simple Notification Hub" width="420">
</picture>

# Simple Notification Hub

Cross-platform notifications with integrated logging for Home Assistant.

Simple Notification Hub (SNH) addresses two common problems when working with Home Assistant notifications: differences in notification implementation across operating systems and the difficulty of tracing notification activity when troubleshooting automations and scripts.

SNH simplifies notification delivery by providing a single, consistent action for Android, iOS and iPadOS Companion App devices while maintaining independent, persistent notification and diagnostic logs. Automations supply the title, message and destinations, and SNH takes care of platform-specific submission and logging.

Simplicity is the project's fundamental design principle. SNH is not intended to become a comprehensive monitoring, event management or alert management platform. Its purpose is to simplify sending notifications and make notification activity traceable, while leaving automation logic and decision-making to Home Assistant.

## Features

- One notification action for all supported mobile platforms.
- Explicit selection of one or more Companion App notification entities.
- Unicode text, multiline messages and automatic length adjustment.
- Independent destination results and best-effort asynchronous receipt recording.
- Configurable duplicate notification and runaway automation protection.
- Independent Notification and Diagnostic Logs with configurable storage limits and automatic rotation.
- Configurable Notification Log retention.
- Downloadable text logs and independent log management through the integration configuration.
- Local storage with no additional account, service or Python package.

## Installation

Install SNH as a custom integration repository through Home Assistant Marketplace, then add the integration in Settings > Devices & services. See the [installation guide](docs/installation.md) for the complete installation and uninstallation procedures and supported versions.

## Quick example

```yaml
action: simple_notification_hub.send
target:
  entity_id: notify.your_phone
data:
  title: "Garage door open"
  message: "The garage door remains open.\nDuration: 15 minutes"
```

## Documentation

- [Installation and configuration](docs/installation.md)
- [User guide](docs/user-guide.md)
- [Technical reference (human-readable)](docs/technical-reference.md)
- [Limitations and considerations](docs/limitations.md)
- [Developer guide](docs/developer-guide.md)
- [Changelog](CHANGELOG.md)

The [AI reference](docs/ai-reference.md) presents the functional specifications in a structured, generic, model-independent format for AI systems assisting with Home Assistant automations and scripts that use SNH. The [llms.txt](llms.txt) index directs AI systems to this reference, the human-readable technical reference and other relevant usage documentation.

## License and support

The software is licensed under [GPLv3](LICENSE). The artwork is licensed under [CC BY-SA 4.0](branding/LICENSE.md). Report issues through the [GitHub issue tracker](https://github.com/LayAlejandro/simple-notification-hub/issues).

If you find SNH useful, voluntary donations are welcome through [Buy Me a Coffee](https://buymeacoffee.com/TheBigOgre). All functionality is available without a donation.

[Why we named it 'Chismocita'?](docs/chismocita.md)

<sub>This integration was developed with the assistance of AI.</sub>
