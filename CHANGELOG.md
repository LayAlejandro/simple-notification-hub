# Changelog

## v.0.4.0 — Chismocita

- Corrected abandoned submission cleanup and isolated unexpected diagnostic and result logging failures.
- Serialized configuration updates to preserve the latest saved settings.
- Hardened notification registration checks and diagnostic exception reporting.
- Improved SQLite integrity checks, interrupted-write recovery, segment isolation and clearing.
- Prevented expired pending results from being added to the Notification Log.
- Added complete uninstallation instructions and clarified download and storage limitations.
- Expanded regression tests for cancellation, permissions, downloads, lifecycle and backup-copy recovery.

## v.0.3.0 — Chismocita

- Added configurable duplicate and runaway protection intervals and a configurable runaway request threshold.
- Extended recent protection history to support live settings changes and independent disabling of both protections.
- Separated log settings, protection settings and individual log management submenus.
- Updated diagnostic suppression details, initial configuration, usage documentation and regression tests.

## v.0.2.1 — Chismocita

- Corrected the validation workflow to accept Python 3.14 patch releases starting at 3.14.2 and below 3.15.
- Added reporting of the selected Python runtime version.

## v.0.2.0 — Chismocita

- Separated successfully submitted notifications from diagnostic warnings and errors in independently managed rolling logs.
- Reduced log storage limits, changed Notification Log retention to days and added independent diagnostic capacity settings.
- Added consistent temporary snapshots, pre-download housekeeping and a single active download restriction.
- Corrected reserved command and title validation, unsupported input diagnostics, protection history recovery and corrupted segment isolation.
- Reduced unnecessary storage operations and improved unexpected error diagnostics.
- Updated initial setup, log management, installation instructions and both functional references.
- Expanded regression tests, corrected the workflow Python baseline and restored `.gitignore`.

## v.0.1.1 — Chismocita

- Expanded the human-readable technical reference with comprehensive functional specifications.
- Reorganized the AI reference into hierarchical, field-by-field specifications.
- Aligned the documentation index, guides and README with the two reference formats.

## v.0.1.0 — Chismocita

- Added a model-independent AI usage reference for Home Assistant automations and scripts.
- Added an llms.txt index and linked the AI documentation from the README.
- Updated the Chismocita link text and footer formatting.

## v.0.0.4 — Chismocita

- Disabled polling automatically during initial configuration while preserving subsequent user preferences.
- Hid the Add service button after configuration by declaring single-instance support in the integration manifest.
- Documented polling behavior and single-instance configuration.
- Added an explanation of the Chismocita nickname and linked it from the README.

## v.0.0.3 — Chismocita

- Added the push notifications category to the integration manifest for Marketplace classification.
- Expanded the initial setup dialog to explain the integration, log settings and notification action.
- Added a setup completion message with notification and log management instructions.

## v.0.0.2 — Chismocita

- Clarified the project purpose, motivation and scope in the README.
- Removed redundant example commentary, replaced personal example names and simplified the AI disclosure.
- Standardized release version notation.

## v.0.0.1 — Chismocita

- Added the unified text notification action for Android, iOS and iPadOS Companion App entities.
- Added Unicode text limits, ellipsis truncation and independent destination submission results.
- Added asynchronous best-effort receipt recording and duplicate/runaway automation protection.
- Added persistent rotating notification logs, configurable retention and size limits, TXT download and confirmed log clearing/removal.
- Included integration branding, Marketplace metadata, documentation, software and artwork licenses, and repository validation workflows.
