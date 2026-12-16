# Developer guide

## Architecture

SNH is a single-instance custom integration with one public notification action. It uses Home Assistant's entity and device registries to identify explicitly supplied Mobile App targets and applies the applicable platform registration. The common native title and message payload includes a unique per-destination tag and confirmation request. It uses the Home Assistant Mobile App integration's existing local push channel and shared cloud submission helper instead of creating its own transport.

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Action, lifecycle, receipt listener and authenticated download view |
| `config_flow.py` | Setup, storage options and confirmed log management/removal |
| `notification.py` | Target resolution and transport adapter |
| `notification_log.py` | Persistent rotating segments, protection history and snapshot export |
| `model.py` | Text limits, duplicate identity, protection decisions and log formatting |
| `const.py` | Technical constants |

The adapter depends on Mobile App internals in the [Home Assistant 2026.12.0 source](https://github.com/home-assistant/core/blob/2026.12.0/homeassistant/components/mobile_app/notify.py), because the standard notification entity action does not expose the confirmation metadata. Review this adapter when updating the supported baseline. The shared cloud helper and local channel retain Home Assistant's transport behavior. The documented [receipt event](https://companion.home-assistant.io/docs/notifications/notification-received/) is correlated using a unique tag; the device identifier is checked when supplied. There is no receipt waiting task.

## Local persistence

The storage implementation uses Python's standard-library SQLite support. Log segments are independent SQLite files (normally rotated around 4 MB); a record larger than a normal segment can occupy its own segment within the configured size cap. Complete older segments are removed under size pressure. Expired records are removed and a partially expired segment is compacted. Each configuration entry has its own storage subdirectory, so removal of an old entry cannot delete a new entry’s data. The independent protection database retains the two most recent timestamps per active fingerprint, sufficient to evaluate both rolling windows. No additional Python packages are required by SNH.

A shared reentrant lock serializes all storage operations, protection reservations, rotation, receipt updates, clear operations and snapshot preparation. Disk I/O runs in Home Assistant's executor. The integration records pending destinations before submission; results and receipt updates do not recreate removed records. On startup, unresolved pending outcomes are marked interrupted. The receipt token identifies the segment, request and destination; tags are unique per destination and stay within 64 characters. TXT export is prepared under the storage lock, then streamed from a temporary file without holding the lock during transfer. This provides a consistent export without loading the entire log into memory.

## Development and validation

The integration source is in `custom_components/simple_notification_hub/`. Python syntax and standalone tests can be checked from the repository root:

```sh
python -m compileall -q custom_components
python -m unittest discover -s tests -v
```

The standalone tests cover pure text and protection functions and the storage implementation. GitHub Actions run these checks, hassfest and Marketplace repository validation. Home Assistant-specific runtime behavior and native phone rendering require a real Home Assistant installation and Companion Apps. Use the [user guide](user-guide.md) example for a basic smoke check.

The [technical reference](technical-reference.md) defines the action contract and operational rules. Review it together with the [structured AI reference](ai-reference.md), and update both and the relevant user documentation when behavior changes. Use the `v.` prefix in GitHub release tags and changelog headings, and the corresponding numeric version in `manifest.json` for Home Assistant compatibility. The software uses GPLv3 and the branding assets use CC BY-SA 4.0.
