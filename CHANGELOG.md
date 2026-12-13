# Changelog

All notable changes to this project will be documented in this file.

## [1.2.0] - 2026-12-13

### Added
- Local Home Assistant brand icons (`custom_components/trackting/brand/icon.png` and `icon@2x.png`) for native UI rendering.
- Bilingual documentation (`README.md` in English, `README.it.md` in Italian) with language switcher and logo header.
- GitHub repository templates (`bug_report.yml`, `SECURITY.md`, `dependabot.yml`) and Hassfest-compliant `manifest.json` / `CONFIG_SCHEMA`.

## [1.1.0] - 2026-12-09

### Added
- Support for retrieving the last known GPS position (`latitude`, `longitude`, `speed`, `heading`, `last_telemetry_at`, `last_event_type`) via `/api/device/100/1/withlastevent` with automatic fallback to `/api/device/10/1`.
- Dedicated, pure, unit-tested `gps_crypto.py` and `normalizer.py` modules following SOLID principles.
- Redaction of per-device cryptographic keys (`chiaveGps`, `chiaveBle`) from normalized coordinator data and `raw` payloads.
- Human-readable GPS fix date/time formatting in `trackting-card.js` (`Fix oggi, HH:MM`, `Fix ieri, HH:MM`, `Fix GG/MM, HH:MM`) using `last_telemetry_at`.
- Automated unit test suite (`tests/test_gps_crypto.py`, `tests/test_normalization.py`) and GitHub Actions CI checks.

### Fixed
- Fixed timezone-naive `datetime` error on `sensor.<vehicle>_ultimo_rilevamento` by normalizing Trackting timestamps as UTC.
- Derived `is_moving` from GPS telemetry speed (`>= 3 km/h`) and added `lucchetto` fallback for `is_armed`.
- Exposed `online` attribute on `device_tracker` for accurate cloud status display in `trackting-card`.
- Removed Home Assistant Core 2027 deprecation warnings (`TrackerEntity` import, `DeviceInfo` dataclass constructor arguments, deprecated `battery_level` override, and `OptionsFlow.__init__`).
- Escaped dynamic strings rendered via HTML in `trackting-card.js`.

## [1.0.0] - 2024-12-01

### Added
- Initial release with Config Flow, Options Flow, device tracker, battery/GSM/calls/speed/last-seen sensors, alarm/armed/moving/connectivity/beacon binary sensors, and custom Lovelace card.
