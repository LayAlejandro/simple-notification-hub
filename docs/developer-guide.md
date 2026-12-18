# Developer guide

## Development and validation

The integration source is in `custom_components/simple_notification_hub/`. The compatibility baseline is Home Assistant 2026.12.0 and Python 3.14.2 or later within the 3.14 CI runtime range. Run these checks from the repository root:

```sh
python -m compileall -q custom_components
python -m unittest discover -s tests -v
```

The tests cover text handling, protection, log storage, failure recovery, download authorization, cancellation, simulated notification actions and integration lifecycle. Backup-copy tests exercise local storage restoration, not the Home Assistant backup service. GitHub Actions run the tests, compilation, hassfest and Marketplace repository validation. Live Home Assistant configuration, transport and phone notification behavior require an installed Home Assistant instance and compatible Companion Apps.

Review the [technical reference](technical-reference.md) and [AI reference](ai-reference.md) together when public functionality changes. Maintain consistent requirements, examples and user documentation. Use the `v.` prefix in GitHub tags and changelog headings and numeric versions in `manifest.json`. The software uses GPLv3 and artwork uses CC BY-SA 4.0.
