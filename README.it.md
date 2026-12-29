<p align="center">
  <img src="custom_components/trackting/brand/icon@2x.png" alt="Trackting GPS Integration Logo" width="128" />
</p>

# Trackting GPS Integration per Home Assistant

[🇬🇧 English](README.md) | 🇮🇹 **Italiano**

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/default)
[![Installazioni Attive](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.trackting.total&label=active%20installs&color=41BDF5)](https://analytics.home-assistant.io/custom_integrations.json)
[![GitHub Release](https://img.shields.io/github/v/release/gianlucasaroni/ha-trackting?color=blue&label=release)](https://github.com/gianlucasaroni/ha-trackting/releases)
[![Validate](https://github.com/gianlucasaroni/ha-trackting/actions/workflows/validate.yml/badge.svg)](https://github.com/gianlucasaroni/ha-trackting/actions/workflows/validate.yml)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.12%2B-brightgreen.svg)](https://www.home-assistant.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Integrazione disponibile su **HACS Default** per collegare i dispositivi di localizzazione e antifurto GPS **Trackting** (*Trackting SMART / SAV3*, *Trackting BIKE*, *Trackting EVO*, *ONE*) direttamente a **Home Assistant**.

> [!NOTE]
> **Disclaimer:** Questo è un progetto indipendente e non ufficiale sviluppato esclusivamente per l'interoperabilità personale con Home Assistant. Non è affiliato, sponsorizzato o approvato da Trackting s.r.l.

---

## 🌟 Funzionalità Principali

* **📍 Device Tracker GPS Nativo (`device_tracker.<veicolo>_posizione`)**:
  * Recupero automatico dell'**ultima posizione GPS nota** (con supporto sia per telemetria in chiaro sia cifrata) direttamente sulla mappa di Home Assistant.
  * Riconoscimento automatico delle **Zone** di Home Assistant (*Casa*, *Lavoro*, *Garage*, ecc.).
  * Attributi completi: `latitude`, `longitude`, `speed`, `heading`, `last_telemetry_at` (timestamp UTC del fix GPS), `last_seen`, `last_event_type`, `online`, `targa`, `is_armed`, `is_alarm`, `is_moving`, `segnale_gsm`, `chiamate_rimanenti`, `batteria_tag_bassa`, `firmwareVersion`, `hwVersion`.
* **📊 Sensori Dedicati**:
  * `sensor.<veicolo>_batteria`: percentuale batteria del tracker (`device_class: battery`).
  * `sensor.<veicolo>_ultimo_rilevamento`: timestamp UTC timezone-aware dell'ultimo messaggio ricevuto (`device_class: timestamp`).
  * `sensor.<veicolo>_velocita`: velocità rilevata in `km/h` (`device_class: speed`).
  * `sensor.<veicolo>_segnale_gsm`: qualità segnale cellulare eSIM (scala `0–31`).
  * `sensor.<veicolo>_chiamate_antifurto_rimanenti`: numero di chiamate vocali di emergenza residue.
* **🚨 Sensori Binari**:
  * `binary_sensor.<veicolo>_allarme_antifurto`: stato allarme furto/movimento sospetto (`device_class: safety`).
  * `binary_sensor.<veicolo>_protezione_inserita`: stato antifurto armato/disarmato (con fallback su `lucchetto`).
  * `binary_sensor.<veicolo>_in_movimento`: stato veicolo in marcia (derivato dalla velocità GPS `>= 3 km/h`, `device_class: moving`).
  * `binary_sensor.<veicolo>_connessione_cloud`: stato attivo/online del dispositivo (`device_class: connectivity`).
  * `binary_sensor.<veicolo>_batteria_tag_portachiavi_scarica`: avviso batteria scarica del tag Bluetooth (`device_class: battery`).
* **🎨 Lovelace Card Personalizzata (`trackting-card`)**:
  * Mappa interattiva Leaflet (tema `dark` o `light`) con marker veicolo, pulsante di ricentraggio e timestamp leggibile del fix GPS (`Fix oggi, HH:MM`, `Fix ieri, HH:MM`, `Fix GG/MM, HH:MM`).
  * Targa italiana con bande blu UE, badge dinamico di protezione/allarme, banner di emergenza, griglia telemetrica completa, barra info hardware, pulsanti rapidi (*Indicazioni* Google Maps / *Aggiorna*) ed **editor visuale GUI** con rilevamento automatico dei sensori.
* **⚙️ Configurazione Grafica (Config Flow + Options Flow)**:
  * Setup completo da interfaccia grafica Home Assistant (nessun YAML obbligatorio).

---

## 📦 Struttura del Progetto

```text
ha-trackting/
├── custom_components/
│   └── trackting/
│       ├── __init__.py           # Setup integrazione, CONFIG_SCHEMA e registrazione card Lovelace
│       ├── brand/                # Asset brand locali Home Assistant (icon.png, icon@2x.png)
│       ├── manifest.json         # Metadati Home Assistant (domain, dependencies, version)
│       ├── const.py              # Costanti di dominio, attributi e default
│       ├── api.py                # Client HTTP asincrono aiohttp con refresh JWT automatico
│       ├── gps_crypto.py         # Decodifica locale telemetria GPS cifrata (PBKDF2 + AES-CBC)
│       ├── normalizer.py         # Normalizzazione payload API e redazione chiavi sensibili
│       ├── coordinator.py        # DataUpdateCoordinator (polling periodico)
│       ├── config_flow.py        # Config Flow e Options Flow
│       ├── device_tracker.py     # Entità device_tracker GPS
│       ├── sensor.py             # Sensori batteria, velocità, GSM, chiamate, ultimo rilevamento
│       ├── binary_sensor.py      # Sensori binari allarme, armato, movimento, cloud, tag
│       ├── strings.json          # Stringhe UI default (EN)
│       ├── translations/
│       │   ├── en.json           # Traduzione Inglese
│       │   └── it.json           # Traduzione Italiano
│       └── frontend/
│           └── trackting-card.js # Card Lovelace personalizzata (/trackting/trackting-card.js)
├── tests/
│   ├── test_gps_crypto.py        # Unit test decodifica e validazione coordinate GPS
│   ├── test_normalization.py     # Unit test normalizzazione API e redazione segreti
│   └── test_api.py               # Tool diagnostico CLI per verifica credenziali/endpoint
├── .github/
│   └── workflows/
│       └── validate.yml          # CI: Hassfest, HACS validation, unit test Python e check JS
├── CHANGELOG.md                  # Storico versioni
├── hacs.json                     # Metadati compatibilità HACS
├── LICENSE                       # Licenza MIT
├── README.md                     # Documentazione (Inglese)
└── README.it.md                  # Documentazione (Italiano)
```

---

## 🚀 Installazione

### Metodo 1: Tramite HACS (Consigliato)
1. Apri **HACS** in Home Assistant.
2. Cerca **Trackting GPS** e selezionalo.
3. Clicca **Scarica**.
4. Riavvia Home Assistant.

*(Oppure usa il collegamento diretto con My Home Assistant:)*

[![Apri il repository in HACS su Home Assistant.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=gianlucasaroni&repository=ha-trackting&category=integration)

### Metodo 2: Installazione Manuale
1. Copia la cartella `custom_components/trackting/` all'interno di `/config/custom_components/` del tuo Home Assistant:
   ```text
   /config/custom_components/trackting/
   ```
2. Riavvia Home Assistant.

---

## ⚙️ Configurazione

1. In Home Assistant vai in **Impostazioni → Dispositivi e Servizi**.
2. Clicca su **Aggiungi Integrazione** e cerca **Trackting GPS**.
3. Inserisci le credenziali del tuo account Trackting:
   * **Email / Username**: email del tuo account Trackting.
   * **Password**: password del tuo account.
   * **Intervallo di aggiornamento**: polling in secondi (default: `300` s = 5 minuti, minimo `60` s).
   * **URL server backend** *(opzionale)*: default `https://saapp.azurewebsites.net`.
4. Conferma: l'integrazione rileva automaticamente tutti i tracker associati all'account.

---

## 🎨 Lovelace Card Personalizzata (`trackting-card`)

### 1. Registrazione Risorsa Lovelace
L'integrazione espone automaticamente la card all'indirizzo `/trackting/trackting-card.js`. Per aggiungerla alle risorse della dashboard:
1. Vai in **Impostazioni → Dashboard → menu 3 puntini → Risorse**.
2. Aggiungi una risorsa di tipo **Modulo JavaScript**:
   * **URL**: `/trackting/trackting-card.js`

### 2. Aggiunta alla Dashboard

Puoi aggiungerla dall'**Editor Visuale** (selezionando `Trackting GPS Card` dal selettore card) oppure in YAML:

#### Configurazione Minima (rilevamento automatico sensori)
```yaml
type: custom:trackting-card
entity: device_tracker.sh350_posizione
vehicle_type: scooter
```

#### Configurazione Completa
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

# Sensori dedicati (opzionali: auto-rilevati se omessi)
battery_sensor: sensor.sh350_batteria
alarm_sensor: binary_sensor.sh350_allarme_antifurto
armed_sensor: binary_sensor.sh350_protezione_inserita
beacon_battery_sensor: binary_sensor.sh350_batteria_tag_portachiavi_scarica
gsm_sensor: sensor.sh350_segnale_gsm
remaining_calls_sensor: sensor.sh350_chiamate_antifurto_rimanenti
speed_sensor: sensor.sh350_velocita

# Visibilità sezioni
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

# Entità extra di Home Assistant (opzionale)
extra_entities:
  - entity: sensor.temperatura_garage
    name: Garage
    icon: mdi:thermometer
```

### Parametri Card
| Parametro | Tipo | Default | Descrizione |
| :--- | :--- | :--- | :--- |
| `type` | string | **Obbligatorio** | `custom:trackting-card` |
| `entity` | string | **Obbligatorio** | Entità `device_tracker` del veicolo |
| `title` | string | Nome dispositivo | Titolo mostrato nell'intestazione |
| `plate` | string | Attributo `targa` | Targa del veicolo |
| `plate_style` | string | `italian` | `italian` (targa EU/IT) oppure `minimal` |
| `vehicle_type` | string | `scooter` | `scooter`, `moto`, `car`, `bike`, `van` |
| `map_theme` | string | `dark` | `dark` oppure `light` |
| `map_height` | number | `230` | Altezza mappa in pixel |
| `zoom` | number | `16` | Livello zoom iniziale (`1–19`) |
| `extra_entities` | list | `[]` | Entità HA aggiuntive da mostrare nella griglia |
| `show_*` | boolean | `true` | Abilita/disabilita singole sezioni della card |

---

## 🛠️ Test Automatici e Diagnostica CLI

### Esecuzione Unit Test
```bash
python3 -m unittest tests/test_gps_crypto.py tests/test_normalization.py -v
node --check custom_components/trackting/frontend/trackting-card.js
```

### Diagnostica CLI (verifica credenziali e posizione)
```bash
python3 tests/test_api.py --email tuo_account@email.com --password tua_password
```

---

## 💡 Esempi di Automazioni

### 1. Notifica Critica in caso di Allarme Antifurto
```yaml
alias: "Trackting - Allarme Antifurto"
trigger:
  - trigger: state
    entity_id: binary_sensor.sh350_allarme_antifurto
    to: "on"
action:
  - action: notify.notify
    data:
      title: "🚨 ALLARME TRACKTING!"
      message: "Rilevato movimento sospetto sul veicolo!"
      data:
        push:
          sound: "critical"
```

### 2. Avviso Batteria Bassa
```yaml
alias: "Trackting - Batteria Bassa"
trigger:
  - trigger: numeric_state
    entity_id: sensor.sh350_batteria
    below: 20
action:
  - action: notify.notify
    data:
      title: "Trackting GPS"
      message: "Batteria del localizzatore sotto il 20%."
```

---

## 🔒 Privacy e Sicurezza

* Tutte le chiamate cloud avvengono esclusivamente tramite **HTTPS** utilizzando il token JWT dell'account configurato dall'utente.
* Le credenziali sono gestite localmente da Home Assistant tramite `ConfigEntry`.
* Le chiavi per-dispositivo restituite dall'API vengono utilizzate solo in memoria per decodificare localmente la telemetria GPS e **vengono rimosse dallo stato del coordinator** (non vengono mai esposte negli attributi delle entità né nei log).
* Nessuna coordinata GPS viene inviata a servizi esterni di reverse geocoding.
* Le stringhe dinamiche nella card Lovelace vengono sanitizzate prima del rendering DOM.
