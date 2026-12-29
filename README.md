<p align="center">
  <img src="custom_components/trackting/brand/icon@2x.png" alt="Trackting GPS Integration Logo" width="128" />
</p>

# Trackting GPS Integration for Home Assistant

🇬🇧 **English** | [🇮🇹 Italiano](README.it.md)

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/default)
[![Active Installs](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.trackting.total&label=active%20installs&color=41BDF5)](https://analytics.home-assistant.io/custom_integrations.json)
[![GitHub Release](https://img.shields.io/github/v/release/gianlucasaroni/ha-trackting?color=blue&label=release)](https://github.com/gianlucasaroni/ha-trackting/releases)
[![Validate](https://github.com/gianlucasaroni/ha-trackting/actions/workflows/validate.yml/badge.svg)](https://github.com/gianlucasaroni/ha-trackting/actions/workflows/validate.yml)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-brightgreen.svg)](https://www.home-assistant.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Official **HACS Default** integration for connecting **Trackting** GPS anti-theft trackers (*Trackting SMART / SAV3*, *Trackting BIKE*, *Trackting EVO*, *ONE*) directly to **Home Assistant**.

> [!NOTE]
> **Disclaimer:** This is an independent, unofficial community integration built strictly for personal Home Assistant interoperability. It is not affiliated with, sponsored by, or endorsed by Trackting s.r.l.

---

## 🌟 Key Features

* **📍 Native GPS Device Tracker (`device_tracker.<vehicle>_posizione`)**:
  * Automatically retrieves the **last known GPS position** (supporting both plaintext and encrypted telemetry) directly on the Home Assistant map.
  * Native **Home Assistant Zone** detection (*Home*, *Work*, *Garage*, etc.).
  * Rich entity attributes: `latitude`, `longitude`, `speed`, `heading`, `last_telemetry_at` (UTC GPS fix timestamp), `last_seen`, `last_event_type`, `online`, `plate`/`targa`, `is_armed`, `is_alarm`, `is_moving`, `segnale_gsm`, `chiamate_rimanenti`, `batteria_tag_bassa`, `firmwareVersion`, `hwVersion`.
* **📊 Dedicated Sensors**:
  * `sensor.<vehicle>_batteria`: tracker battery percentage (`device_class: battery`).
  * `sensor.<vehicle>_ultimo_rilevamento`: timezone-aware UTC timestamp of the latest message (`device_class: timestamp`).
  * `sensor.<vehicle>_velocita`: current speed in `km/h` (`device_class: speed`).
  * `sensor.<vehicle>_segnale_gsm`: eSIM cellular signal quality (`0–31` scale).
  * `sensor.<vehicle>_chiamate_antifurto_rimanenti`: remaining emergency alarm phone calls.
* **🚨 Binary Sensors**:
  * `binary_sensor.<vehicle>_allarme_antifurto`: theft / suspicious movement alarm state (`device_class: safety`).
  * `binary_sensor.<vehicle>_protezione_inserita`: armed/disarmed anti-theft status (with `lucchetto` fallback).
  * `binary_sensor.<vehicle>_in_movimento`: moving state derived from GPS speed (`>= 3 km/h`, `device_class: moving`).
  * `binary_sensor.<vehicle>_connessione_cloud`: cloud active/online status (`device_class: connectivity`).
  * `binary_sensor.<vehicle>_batteria_tag_portachiavi_scarica`: Bluetooth keyfob tag low-battery warning (`device_class: battery`).
* **🎨 Custom Lovelace Card (`trackting-card`)**:
  * Interactive Leaflet map (`dark` or `light` theme) with custom vehicle marker, recenter button, and readable GPS fix timestamp (`Fix oggi, HH:MM`, `Fix ieri, HH:MM`, `Fix GG/MM, HH:MM`).
  * EU/Italian license plate badge, dynamic protection/alarm pill, animated emergency banner, full telemetry grid, hardware info bar, quick action buttons (*Directions* in Google Maps / *Refresh*), and a built-in **Visual Card Editor** with automatic sensor discovery.
* **⚙️ UI Configuration (Config Flow & Options Flow)**:
  * Full setup and polling interval tuning directly from the Home Assistant UI (no YAML required).

---

## 📦 Project Structure

```text
ha-trackting/
├── custom_components/
│   └── trackting/
│       ├── __init__.py           # Integration setup, CONFIG_SCHEMA, Lovelace static path
│       ├── brand/                # Local Home Assistant brand assets (icon.png, icon@2x.png)
│       ├── manifest.json         # Home Assistant manifest (domain, dependencies, version)
│       ├── const.py              # Domain constants, attributes, defaults
│       ├── api.py                # Async aiohttp cloud client with automatic JWT refresh
│       ├── gps_crypto.py         # Local GPS telemetry decoding (PBKDF2 + AES-CBC)
│       ├── normalizer.py         # API payload normalization & per-device key redaction
│       ├── coordinator.py        # DataUpdateCoordinator (periodic cloud polling)
│       ├── config_flow.py        # UI Config Flow & Options Flow
│       ├── device_tracker.py     # GPS device_tracker entity
│       ├── sensor.py             # Battery, speed, GSM, calls, and last-seen sensors
│       ├── binary_sensor.py      # Alarm, armed, moving, connectivity, and keyfob sensors
│       ├── strings.json          # Default UI strings (EN)
│       ├── translations/
│       │   ├── en.json           # English translations
│       │   └── it.json           # Italian translations
│       └── frontend/
│           └── trackting-card.js # Custom Lovelace card (/trackting/trackting-card.js)
├── tests/
│   ├── test_gps_crypto.py        # Unit tests for GPS telemetry decoding & validation
│   ├── test_normalization.py     # Unit tests for API normalization & secret redaction
│   └── test_api.py               # Standalone CLI diagnostic tool
├── .github/
│   └── workflows/
│       └── validate.yml          # CI: Hassfest, HACS validation, Python unit tests, JS check
├── CHANGELOG.md                  # Release changelog
├── hacs.json                     # HACS metadata
├── LICENSE                       # MIT License
├── README.md                     # Documentation (English)
└── README.it.md                  # Documentation (Italian)
```

---

## 🚀 Installation

### Method 1: HACS (Recommended)
1. Open **HACS** in Home Assistant.
2. Search for **Trackting GPS** and select it.
3. Click **Download**.
4. Restart Home Assistant.

*(Or click the quick link below if you use My Home Assistant:)*

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=gianlucasaroni&repository=ha-trackting&category=integration)

### Method 2: Manual Installation
1. Copy `custom_components/trackting/` into your Home Assistant configuration folder:
   ```text
   /config/custom_components/trackting/
   ```
2. Restart Home Assistant.

---

## ⚙️ Configuration

1. Go to **Settings → Devices & Services** in Home Assistant.
2. Click **Add Integration** and search for **Trackting GPS**.
3. Enter your Trackting account details:
   * **Email / Username**: your Trackting account email.
   * **Password**: your Trackting account password.
   * **Update interval**: polling interval in seconds (default: `300` s = 5 minutes, minimum `60` s).
   * **Backend server URL** *(optional)*: default `https://saapp.azurewebsites.net`.
4. Submit to automatically discover all trackers linked to your account.

---

## 🎨 Custom Lovelace Card (`trackting-card`)

### 1. Register the Lovelace Resource
The integration automatically serves the card at `/trackting/trackting-card.js`. Register it in your dashboard resources:
1. Go to **Settings → Dashboards → top-right 3-dot menu → Resources**.
2. Add a **JavaScript Module** resource:
   * **URL**: `/trackting/trackting-card.js`

### 2. Add the Card to Your Dashboard

Add `Trackting GPS Card` from the **Visual Editor** or configure it via YAML:

#### Minimal Configuration (auto-discovers sibling sensors)
```yaml
type: custom:trackting-card
entity: device_tracker.sh350_posizione
vehicle_type: scooter
```

#### Full Configuration
```yaml
type: custom:trackting-card
entity: device_tracker.sh350_posizione
title: SH 350
plate: AB123CD
plate_style: italian        # italian | minimal
vehicle_type: scooter       # scooter | moto | car | bike | van
map_theme: dark             # dark | light
map_height: 230
zoom: 16

# Dedicated sensors (optional: auto-detected when omitted)
battery_sensor: sensor.sh350_batteria
alarm_sensor: binary_sensor.sh350_allarme_antifurto
armed_sensor: binary_sensor.sh350_protezione_inserita
beacon_battery_sensor: binary_sensor.sh350_batteria_tag_portachiavi_scarica
gsm_sensor: sensor.sh350_segnale_gsm
remaining_calls_sensor: sensor.sh350_chiamate_antifurto_rimanenti
speed_sensor: sensor.sh350_velocita

# Section visibility toggles
show_map: true
show_plate: true
show_status_badge: true
show_battery: true
show_beacon: true
show_gsm: true
show_calls: true
show_speed: true
show_last_seen: true
show_device_info: true
show_actions: true

# Extra Home Assistant entities rendered in the telemetry grid (optional)
extra_entities:
  - entity: sensor.garage_temperature
    name: Garage
    icon: mdi:thermometer
```

### Card Options
| Option | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `type` | string | **Required** | `custom:trackting-card` |
| `entity` | string | **Required** | Vehicle `device_tracker` entity ID |
| `title` | string | Device name | Card header title |
| `plate` | string | `targa` attribute | Vehicle license plate |
| `plate_style` | string | `italian` | `italian` (EU/IT plate) or `minimal` |
| `vehicle_type` | string | `scooter` | `scooter`, `moto`, `car`, `bike`, or `van` |
| `map_theme` | string | `dark` | `dark` or `light` map styling |
| `map_height` | number | `230` | Map container height in pixels |
| `zoom` | number | `16` | Initial map zoom level (`1–19`) |
| `extra_entities` | list | `[]` | Additional HA entities to display in the grid |
| `show_*` | boolean | `true` | Toggle visibility of individual card sections |

---

## 🛠️ Unit Tests & CLI Diagnostics

### Run Automated Tests
```bash
python3 -m unittest tests/test_gps_crypto.py tests/test_normalization.py -v
node --check custom_components/trackting/frontend/trackting-card.js
```

### CLI Diagnostic Tool
```bash
python3 tests/test_api.py --email your_account@email.com --password your_password
```

---

## 💡 Automation Examples

### 1. Critical Notification on Anti-Theft Alarm
```yaml
alias: "Trackting - Anti-Theft Alarm"
trigger:
  - trigger: state
    entity_id: binary_sensor.sh350_allarme_antifurto
    to: "on"
action:
  - action: notify.notify
    data:
      title: "🚨 TRACKTING ALARM!"
      message: "Suspicious movement detected on your vehicle!"
      data:
        push:
          sound: "critical"
```

### 2. Low Battery Alert
```yaml
alias: "Trackting - Low Battery"
trigger:
  - trigger: numeric_state
    entity_id: sensor.sh350_batteria
    below: 20
action:
  - action: notify.notify
    data:
      title: "Trackting GPS"
      message: "Tracker battery is below 20%."
```

---

## 🔒 Privacy & Security

* All cloud requests use **HTTPS** with the authenticated user's own JWT session token.
* Credentials are stored locally by Home Assistant via `ConfigEntry`.
* Per-device keys returned by the API are used strictly in memory to decode GPS telemetry locally and are **redacted from coordinator state** (never exposed in entity attributes or logs).
* No GPS coordinates are sent to third-party reverse-geocoding services.
* Dynamic strings in the Lovelace card are HTML-escaped prior to DOM rendering.
