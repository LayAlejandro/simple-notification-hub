# Installation and configuration

## Requirements

| Component | Minimum supported version |
| --- | --- |
| Home Assistant Core | 2026.12.0 |
| Android Companion App | 2026.11.1 |
| iOS Companion App | 2026.12.0 |
| iPadOS Companion App | 2026.12.0 |

The Companion App must be registered with Home Assistant, notification permissions must be enabled, and the receiving device must have a working `notify` entity supplied by the Mobile App integration. The user is responsible for updating the apps and configuring the devices. SNH does not check installed Companion App versions. The version baselines are based on the stable [Android](https://github.com/home-assistant/android/releases) and [Apple](https://github.com/home-assistant/iOS/releases) releases available on December 14, 2026.

An administrator account is required for integration configuration and log management.

## Install through Marketplace

1. Open **Settings > Marketplace** in Home Assistant.
2. Open the Marketplace menu and select **Custom repositories**. Connect GitHub if prompted.
3. Add `https://github.com/LayAlejandro/simple-notification-hub` as an **Integration** repository.
4. Open Simple Notification Hub in Marketplace and install it. Restart Home Assistant if requested.
5. Open **Settings > Devices & services**, select **Add integration**, and search for **Simple Notification Hub**.
6. Set the log retention and maximum storage size, then submit the configuration.

SNH supports a single integration instance per Home Assistant installation. After configuration, Home Assistant hides the **Add service** button. No YAML configuration, separate recipient registration or additional account is required.

See the [Home Assistant Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/) for the custom repository workflow.

## Polling preference

Polling is disabled automatically during initial configuration. To change the preference, open the SNH service in **Settings > Devices & services**, select its three-dot menu, open **System options** and change **Enable polling for changes**. SNH preserves your selection on subsequent restarts and updates. See [polling behavior](technical-reference.md#polling) for details.

## Configure storage

Open **Settings > Devices & services > Simple Notification Hub > Configure > Log settings**.

| Setting | Default | Accepted values |
| --- | ---: | --- |
| Retention (hours) | 48 | Blank or a whole number of zero or greater |
| Maximum log size (MB) | 1,000 | Whole numbers from 256 to 5,000 |

Blank or zero retention disables time-based expiration. The maximum log size always applies. The storage limit uses decimal MB (1 MB = 1,000,000 bytes). Reducing either limit may permanently delete older records when the settings are saved. Space is allocated as needed; see [disk space and backups](limitations.md#disk-space-and-backups).

## Remove the integration

**Removal permanently deletes the local notification log and runaway protection history.** Download any records you wish to keep first.

1. Open the SNH integration's **Configure** menu.
2. Select **Remove integration**.
3. Read the warning, enable the confirmation option and submit.
4. If you also wish to remove the installed integration files, uninstall the package from Marketplace.

Home Assistant also provides a native integration removal command. It invokes the same deletion hook, but its standard confirmation may not show the SNH-specific warning. Reinstalling the integration starts a new log and uses the default configuration. Existing backups and previously downloaded files are not deleted by SNH.

If Home Assistant reports a local storage deletion error, an administrator can remove the residual directory `.storage/simple_notification_hub/` in the Home Assistant configuration directory after removing the integration.
