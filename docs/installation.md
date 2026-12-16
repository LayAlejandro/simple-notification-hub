# Installation and configuration

## Requirements

See the [minimum supported versions and requirements](technical-reference.md#requirements). The version baselines correspond to the stable [Android](https://github.com/home-assistant/android/releases) and [Apple](https://github.com/home-assistant/iOS/releases) releases available on December 14, 2026.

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

Set retention in hours and the maximum log size in MB. Defaults are 48 hours and 1,000 MB. Blank or zero retention disables time-based expiration. See the [configuration reference](technical-reference.md#configuration-and-log-management) for accepted values and limits.

Reducing either limit may permanently delete older records when the settings are saved. See [disk space and backups](limitations.md#disk-space-and-backups).

## Remove the integration

**Removal permanently deletes the local notification log and runaway protection history.** Download any records you wish to keep first.

1. Open the SNH integration's **Configure** menu.
2. Select **Remove integration**.
3. Read the warning, enable the confirmation option and submit.
4. If you also wish to remove the installed integration files, uninstall the package from Marketplace.

Home Assistant also provides a native integration removal command. It invokes the same deletion hook, but its standard confirmation may not show the SNH-specific warning. Reinstalling the integration starts a new log and uses the default configuration. Existing backups and previously downloaded files are not deleted by SNH.

If Home Assistant reports a local storage deletion error, an administrator can remove the residual directory `.storage/simple_notification_hub/` in the Home Assistant configuration directory after removing the integration.
