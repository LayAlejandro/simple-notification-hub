# Installation and configuration

## Requirements

See the [minimum supported versions and requirements](technical-reference.md#requirements). The version baselines correspond to the stable [Android](https://github.com/home-assistant/android/releases) and [Apple](https://github.com/home-assistant/iOS/releases) releases available on December 14, 2026.

An administrator account is required for integration configuration and log management.

## Install through Marketplace

1. Open **Settings > Marketplace** in Home Assistant.
2. Select **Add from link** in the upper-right corner. Connect GitHub if prompted.
3. Enter `https://github.com/LayAlejandro/simple-notification-hub` and select **Add**. Choose **Integration** if the repository type is not detected automatically.
4. Open Simple Notification Hub in Marketplace and install it. Restart Home Assistant if requested.
5. Open **Settings > Devices & services**, select **Add integration**, and search for **Simple Notification Hub**.
6. Set the Notification Log retention, maximum size of each log and three automation protection settings, then submit the configuration. All six settings have defaults.

SNH supports a single integration instance per Home Assistant installation. After configuration, Home Assistant hides the **Add service** button. No YAML configuration, separate recipient registration or additional account is required.

See the [Home Assistant Marketplace documentation](https://www.home-assistant.io/integrations/marketplace/) for the custom repository workflow.

## Polling preference

Polling is disabled automatically during initial configuration. To change the preference, open the SNH service in **Settings > Devices & services**, select its three-dot menu, open **System options** and change **Enable polling for changes**. SNH preserves your selection on subsequent restarts and updates. See [polling behavior](technical-reference.md#polling) for details.

## Configure storage

Open **Settings > Devices & services > Simple Notification Hub > Configure > Log settings**.

| Setting | Default | Accepted values |
| --- | ---: | --- |
| Notification Log retention (days) | 7 | 0–366 |
| Maximum Notification Log size (MB) | 50 | 10–250 |
| Maximum Diagnostic Log size (MB) | 10 | 1–50 |

Zero retention disables time-based expiration. The Diagnostic Log has no time-based expiration. Both logs rotate independently under their configured size limits. Reducing a limit may permanently delete older records when settings are saved. See the [configuration reference](technical-reference.md#configuration-and-log-management) for details.

Allow additional free disk space when downloading a log. At the default settings, the combined capacity is 60 MB, and a download can require another 50 MB for a temporary copy. At the maximum settings, allow 300 MB for the logs plus up to 250 MB for the copy, excluding database overhead, protection history, isolated damaged files and backups. See [disk space and backups](limitations.md#disk-space-and-backups).

## Configure automation protection

Open **Settings > Devices & services > Simple Notification Hub > Configure > Automation protection settings**.

| Setting | Default | Accepted values |
| --- | ---: | --- |
| Duplicate protection interval (seconds) | 60 | 0–600 |
| Runaway protection interval (minutes) | 5 | 0–60 |
| Runaway protection threshold (requests) | 3 | 2–20 |

Zero disables the corresponding protection independently. The threshold includes the current request and indicates when suppression begins, not how many requests are allowed. The threshold has no effect when runaway protection is disabled. Changes apply when saved without requiring a restart or clearing protection history. See [runaway automation protection](technical-reference.md#runaway-automation-protection) for the detailed rules.

To download or clear either log, open its **Notification Log** or **Diagnostic Log** submenu in Configure.

## Remove the integration

**Removal permanently deletes the local Notification Log, Diagnostic Log, temporary data and runaway protection history.** Download any records you wish to keep first.

Removing the configuration entry and uninstalling the Marketplace package are separate operations. To uninstall SNH completely:

1. Download any required records. Review automations, scripts and other configurations that call `simple_notification_hub.send`; replace or remove those calls before uninstalling. Disable any affected automation until its configuration is corrected.
2. Open **Settings > Devices & services > Simple Notification Hub > Configure** and select **Remove integration**. Read the warning, enable the confirmation option and submit. Home Assistant's native integration removal command also invokes the deletion hook, but its confirmation may not display the SNH-specific warning.
3. Open **Settings > Marketplace**, find Simple Notification Hub, open its three-dot menu, select **Uninstall** and confirm. If Home Assistant already offered to uninstall the package when you removed the integration, verify that the package is no longer installed instead of repeating the operation.
4. Restart Home Assistant to unload any remaining integration code and HTTP routes from memory.
5. Verify that the SNH configuration entry is absent from **Devices & services**, the package is no longer installed in Marketplace, and `simple_notification_hub.send` is no longer available in **Developer tools > Actions**. The repository can remain visible in the Marketplace catalog without being installed.
6. If uninstalling was incomplete, inspect the Home Assistant configuration directory using an authorized file manager or terminal. The installed package directory `custom_components/simple_notification_hub/` and the SNH data directory `.storage/simple_notification_hub/` should be absent. If a removal error left either directory behind, remove only those SNH-specific directories after confirming the integration and package are removed. Restart Home Assistant again if you removed residual files. Do not edit or delete Home Assistant's shared `.storage` files.

SNH does not install separate YAML configuration, dashboard resources or Python packages. Existing automations, scripts, previously downloaded files and backups are not deleted by SNH. Retain or remove those copies separately as needed. Marketplace-managed repository metadata and shared Home Assistant system logs are not SNH data and should not be deleted manually.

For a clean reinstallation, finish the uninstallation and restart before installing again through Marketplace. Restart if requested, then add and configure SNH. A new configuration entry uses the default settings and empty logs. A normal supported update does not require deleting the integration or its logs.

See the [Marketplace uninstallation procedure](https://www.home-assistant.io/integrations/marketplace/#uninstalling-a-repository).
