/**
 * Trackting GPS Lovelace Card for Home Assistant
 * Designed to match the official Trackting App & Web UI aesthetics.
 * Author: Antigravity
 * Version: 1.0.0
 */

const CARD_VERSION = "1.2.1";
const LEAFLET_CSS_URL = "/trackting/leaflet/leaflet.css";
const LEAFLET_JS_URL = "/trackting/leaflet/leaflet.js";

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

// Register card metadata for Lovelace Card Picker UI
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === "trackting-card")) {
  window.customCards.push({
    type: "trackting-card",
    name: "Trackting GPS Card",
    description: "Scheda fedele all'app ufficiale Trackting: mappa interattiva, targa italiana, stato antifurto, batteria tracker e tag, segnale GSM, chiamate e sensori personalizzati.",
    preview: true,
    documentationURL: "https://github.com/gianlucasaroni/ha-trackting",
  });
}

/**
 * Shared Leaflet library loader with Promise-based singleton to prevent
 * duplicate downloads and race conditions across multiple card instances.
 */
let _leafletLoadingPromise = null;
function loadLeafletGlobal() {
  if (window.L) return Promise.resolve(window.L);
  if (_leafletLoadingPromise) return _leafletLoadingPromise;

  _leafletLoadingPromise = new Promise((resolve, reject) => {
    if (!document.getElementById("leaflet-css")) {
      const link = document.createElement("link");
      link.id = "leaflet-css";
      link.rel = "stylesheet";
      link.href = LEAFLET_CSS_URL;
      document.head.appendChild(link);
    }

    const existingScript = document.getElementById("leaflet-js");
    if (existingScript) {
      if (window.L) {
        resolve(window.L);
      } else {
        existingScript.addEventListener("load", () => resolve(window.L));
        existingScript.addEventListener("error", (err) => reject(err));
      }
      return;
    }

    const script = document.createElement("script");
    script.id = "leaflet-js";
    script.src = LEAFLET_JS_URL;
    script.onload = () => resolve(window.L);
    script.onerror = (err) => reject(err);
    document.head.appendChild(script);
  });

  return _leafletLoadingPromise;
}

/**
 * Robustly extract Trackting Hardware Device ID from attributes or entity ID.
 * Supports attributes (device_id, idDevice, serial, imei) and entity IDs like:
 * device_tracker.trackting_70aa11bb22cc_tracker -> 70AA11BB22CC
 */
function extractTracktingDeviceId(entityId, attrs = {}, hass = null) {
  if (attrs && attrs.device_id) return String(attrs.device_id).toUpperCase();
  if (attrs && attrs.idDevice) return String(attrs.idDevice).toUpperCase();
  if (attrs && attrs.deviceId) return String(attrs.deviceId).toUpperCase();
  if (attrs && attrs.serial) return String(attrs.serial).toUpperCase();
  if (attrs && attrs.imei) return String(attrs.imei).toUpperCase();
  if (attrs && attrs.raw && attrs.raw.idDevice) return String(attrs.raw.idDevice).toUpperCase();

  if (entityId) {
    const raw = String(entityId).replace(/^(device_tracker|sensor|binary_sensor)\./, "");
    const m = raw.match(/trackting_([a-zA-Z0-9]+)/i);
    if (m && m[1]) {
      const candidate = m[1].replace(/_(tracker|posizione|gps|batteria|allarme|speed|gsm)$/i, "").toUpperCase();
      if (!["TRACKER", "GPS", "DEVICE", "MOTO", "AUTO"].includes(candidate)) {
        return candidate;
      }
    }
    const m2 = raw.match(/_([a-fA-F0-9]{8,16})/);
    if (m2 && m2[1]) {
      return m2[1].toUpperCase();
    }
  }

  // Cross-entity search across sibling sensors
  if (hass && hass.states && entityId) {
    const basePrefix = String(entityId).replace(/^(device_tracker|sensor|binary_sensor)\./, "").replace(/_(posizione|tracker|gps)$/i, "").toLowerCase();
    for (const [k, s] of Object.entries(hass.states)) {
      if (k.toLowerCase().includes(basePrefix)) {
        const sa = s.attributes || {};
        const devId = sa.device_id || sa.idDevice || sa.deviceId || sa.serial || (sa.raw && sa.raw.idDevice);
        if (devId) return String(devId).toUpperCase();
      }
    }
  }
  return "";
}

class TracktingCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._map = null;
    this._marker = null;
    this._leafletLoaded = false;
    this._lastCoords = null;
    this._rendered = false;
    this._config = null;
  }

  static getConfigElement() {
    return document.createElement("trackting-card-editor");
  }

  static getStubConfig(hass) {
    let foundEntity = "";
    let foundTitle = "";
    let foundPlate = "";
    let foundDevId = "";
    if (hass && hass.states) {
      const trackerId = Object.keys(hass.states).find(k =>
        k.startsWith("device_tracker.") &&
        (k.includes("trackting") || hass.states[k]?.attributes?.targa || hass.states[k]?.attributes?.is_armed !== undefined)
      );
      if (trackerId) {
        foundEntity = trackerId;
        const attrs = hass.states[trackerId]?.attributes || {};
        foundPlate = attrs.targa || attrs.plate || (attrs.raw && attrs.raw.targa) || "";
        foundDevId = extractTracktingDeviceId(trackerId, attrs);
        foundTitle = (attrs.device_name || attrs.friendly_name || "").replace(/\s*(posizione|tracker|gps|device_tracker)\s*$/i, "").trim();
      }
    }
    return {
      entity: foundEntity,
      title: foundTitle,
      plate: foundPlate,
      device_id: foundDevId,
      plate_style: "italian",
      vehicle_type: "scooter",
      theme: "dark",
      show_map: true,
      show_plate: true,
      show_status_badge: true,
      show_battery: true,
      show_beacon: true,
      show_gsm: true,
      show_calls: true,
      show_speed: true,
      show_last_seen: true,
      show_device_info: true,
      show_actions: true,
      map_height: 230,
      zoom: 16,
      map_theme: "dark",
      extra_entities: [],
    };
  }

  setConfig(config) {
    if (!config) {
      throw new Error("Configurazione non valida per trackting-card.");
    }
    this._config = {
      entity: "",
      title: "",
      plate: "",
      device_id: "",
      plate_style: "italian",
      vehicle_type: "scooter",
      theme: "dark",
      show_map: true,
      show_plate: true,
      show_status_badge: true,
      show_battery: true,
      show_beacon: true,
      show_gsm: true,
      show_calls: true,
      show_speed: true,
      show_last_seen: true,
      show_device_info: true,
      show_actions: true,
      map_height: 230,
      zoom: 16,
      map_theme: "dark",
      extra_entities: [],
      ...config,
    };

    this._render();
    if (this._leafletLoaded) {
      this._initMap();
    }
    if (this._hass) {
      this._updateCard();
    }
  }

  set hass(hass) {
    this._hass = hass;
    this._updateCard();
  }

  connectedCallback() {
    this._loadLeaflet();
  }

  disconnectedCallback() {
    if (this._map) {
      this._map.remove();
      this._map = null;
    }
  }

  async _loadLeaflet() {
    try {
      await loadLeafletGlobal();
      this._leafletLoaded = true;
      this._initMap();
    } catch (err) {
      console.warn("TracktingCard: Errore caricamento Leaflet locale:", err);
    }
  }

  _getVehicleIcon(type) {
    switch (type?.toLowerCase()) {
      case "moto":
      case "motorcycle":
        return "mdi:motorbike";
      case "scooter":
        return "mdi:moped";
      case "car":
      case "auto":
        return "mdi:car-side";
      case "bike":
      case "ebike":
      case "bicicletta":
        return "mdi:bicycle";
      case "van":
      case "camper":
      case "furgone":
        return "mdi:van-passenger";
      default:
        return "mdi:moped";
    }
  }

  _formatRelativeTime(date) {
    if (!date || isNaN(date.getTime())) return "--:--";
    const now = new Date();
    const diffSec = Math.floor((now.getTime() - date.getTime()) / 1000);
    if (diffSec < 60) return "Adesso";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)} min fa`;
    const isSameDay =
      date.getFullYear() === now.getFullYear() &&
      date.getMonth() === now.getMonth() &&
      date.getDate() === now.getDate();
    const timeStr = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    if (isSameDay) {
      return `Oggi, ${timeStr}`;
    }
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    const isYesterday =
      date.getFullYear() === yesterday.getFullYear() &&
      date.getMonth() === yesterday.getMonth() &&
      date.getDate() === yesterday.getDate();
    if (isYesterday) {
      return `Ieri, ${timeStr}`;
    }
    const dateStr = date.toLocaleDateString([], { day: "2-digit", month: "2-digit" });
    return `${dateStr}, ${timeStr}`;
  }

  _formatFixTimestamp(date) {
    if (!date || isNaN(date.getTime())) return "Fix --:--";
    const now = new Date();
    const timeStr = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    const isSameDay =
      date.getFullYear() === now.getFullYear() &&
      date.getMonth() === now.getMonth() &&
      date.getDate() === now.getDate();
    if (isSameDay) {
      return `Fix oggi, ${timeStr}`;
    }
    const yesterday = new Date(now);
    yesterday.setDate(now.getDate() - 1);
    const isYesterday =
      date.getFullYear() === yesterday.getFullYear() &&
      date.getMonth() === yesterday.getMonth() &&
      date.getDate() === yesterday.getDate();
    if (isYesterday) {
      return `Fix ieri, ${timeStr}`;
    }
    const dateStr = date.toLocaleDateString([], { day: "2-digit", month: "2-digit" });
    return `Fix ${dateStr}, ${timeStr}`;
  }

  _render() {
    if (!this.shadowRoot || !this._config) return;

    const icon = this._getVehicleIcon(this._config.vehicle_type);
    const mapHeight = parseInt(this._config.map_height, 10) || 230;

    this.shadowRoot.innerHTML = `
      <link rel="stylesheet" href="${LEAFLET_CSS_URL}" />
      <style>
        /* Essential Leaflet rules inside Shadow DOM to avoid tile drift */
        .leaflet-pane, .leaflet-tile, .leaflet-marker-icon, .leaflet-marker-shadow,
        .leaflet-tile-container, .leaflet-pane > svg, .leaflet-pane > canvas,
        .leaflet-zoom-box, .leaflet-image-layer, .leaflet-layer {
          position: absolute; left: 0; top: 0;
        }
        .leaflet-container {
          overflow: hidden !important;
          -ms-touch-action: none;
          touch-action: none;
        }
        .leaflet-tile-container { pointer-events: none; }
        .leaflet-tile {
          -webkit-user-select: none;
          -moz-user-select: none;
          user-select: none;
          -webkit-user-drag: none;
          max-width: none !important;
          max-height: none !important;
        }
        .map-tiles-dark {
          filter: brightness(0.6) invert(1) contrast(3) hue-rotate(200deg) saturate(0.3) brightness(0.7);
        }
        .map-tiles-light {
          filter: none;
        }

        :host {
          display: block;
          font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
          --trackting-bg-dark: #0B1322;
          --trackting-card-bg: linear-gradient(180deg, #121E34 0%, #090F1C 100%);
          --trackting-surface: rgba(255, 255, 255, 0.035);
          --trackting-surface-hover: rgba(255, 255, 255, 0.07);
          --trackting-border: rgba(255, 255, 255, 0.08);
          --trackting-blue: #00A3FF;
          --trackting-blue-glow: rgba(0, 163, 255, 0.35);
          --trackting-green: #05D686;
          --trackting-green-glow: rgba(5, 214, 134, 0.28);
          --trackting-red: #EF4444;
          --trackting-red-glow: rgba(239, 68, 68, 0.4);
          --trackting-amber: #F59E0B;
          --trackting-text-main: #F8FAFC;
          --trackting-text-muted: #8E9BAE;
          --card-radius: var(--ha-card-border-radius, 22px);
        }

        .trackting-wrapper {
          background: var(--trackting-card-bg);
          border-radius: var(--card-radius);
          border: 1px solid var(--trackting-border);
          box-shadow: 0 16px 40px rgba(0, 0, 0, 0.45);
          overflow: hidden;
          color: var(--trackting-text-main);
          position: relative;
        }

        /* Top Brand Bar */
        .brand-bar {
          padding: 10px 18px 4px 18px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          font-size: 0.68rem;
          font-weight: 800;
          letter-spacing: 2px;
          text-transform: uppercase;
          color: var(--trackting-blue);
        }

        .brand-logo {
          display: flex;
          align-items: center;
          gap: 6px;
        }

        .brand-dot {
          width: 6px;
          height: 6px;
          border-radius: 50%;
          background: var(--trackting-blue);
          box-shadow: 0 0 8px var(--trackting-blue);
        }

        .brand-connection {
          display: flex;
          align-items: center;
          gap: 5px;
          font-size: 0.7rem;
          letter-spacing: 0.5px;
          color: var(--trackting-text-muted);
          font-weight: 600;
          text-transform: none;
        }

        .conn-dot {
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: var(--trackting-green);
          box-shadow: 0 0 8px var(--trackting-green);
        }

        /* Vehicle Card Header */
        .card-header {
          padding: 8px 18px 14px 18px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 12px;
        }

        .header-left {
          display: flex;
          align-items: center;
          gap: 14px;
          min-width: 0;
        }

        .vehicle-avatar {
          width: 50px;
          height: 50px;
          flex-shrink: 0;
          border-radius: 16px;
          background: linear-gradient(135deg, #1B2942 0%, #0E1726 100%);
          border: 1px solid rgba(255, 255, 255, 0.12);
          display: flex;
          align-items: center;
          justify-content: center;
          color: var(--trackting-blue);
          box-shadow: 0 4px 16px rgba(0, 0, 0, 0.35);
          transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        }

        .vehicle-avatar ha-icon {
          --mdc-icon-size: 28px;
        }

        .vehicle-avatar.alarm-active {
          background: linear-gradient(135deg, #EF4444 0%, #B91C1C 100%);
          color: white;
          border-color: #F87171;
          box-shadow: 0 0 24px var(--trackting-red-glow);
          animation: pulse-ring 1.2s infinite;
        }

        @keyframes pulse-ring {
          0% { transform: scale(1); }
          50% { transform: scale(1.08); }
          100% { transform: scale(1); }
        }

        .vehicle-titles {
          display: flex;
          flex-direction: column;
          gap: 3px;
          min-width: 0;
        }

        .vehicle-title {
          margin: 0;
          font-size: 1.22rem;
          font-weight: 700;
          letter-spacing: -0.3px;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        /* Real Italian Style License Plate */
        .plate-container {
          display: inline-flex;
          align-items: stretch;
          margin-top: 2px;
          border-radius: 4px;
          overflow: hidden;
          box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
          font-family: -apple-system, "DIN Alternate", "Franklin Gothic Medium", Arial, sans-serif;
          border: 1px solid rgba(255, 255, 255, 0.15);
        }

        .plate-eu-strip {
          background: #003399;
          color: #FFCC00;
          padding: 2px 4px;
          display: flex;
          flex-direction: column;
          align-items: center;
          justify-content: center;
          font-size: 0.5rem;
          line-height: 1;
          font-weight: 900;
        }

        .plate-eu-strip .country {
          color: #FFFFFF;
          font-size: 0.65rem;
          font-weight: 800;
          margin-top: 1px;
        }

        .plate-number-box {
          background: #FFFFFF;
          color: #111827;
          font-weight: 800;
          font-size: 0.78rem;
          letter-spacing: 1.8px;
          padding: 2px 8px;
          display: flex;
          align-items: center;
          justify-content: center;
          text-transform: uppercase;
        }

        .plate-right-strip {
          background: #003399;
          padding: 2px 4px;
          display: flex;
          align-items: center;
          justify-content: center;
        }

        .plate-right-strip .circle {
          width: 8px;
          height: 8px;
          border-radius: 50%;
          border: 1px solid #FFCC00;
        }

        /* Minimal fallback plate */
        .plate-badge-minimal {
          display: inline-flex;
          align-items: center;
          background: rgba(255, 255, 255, 0.1);
          color: var(--trackting-text-main);
          font-weight: 700;
          font-size: 0.75rem;
          letter-spacing: 1px;
          padding: 2px 8px;
          border-radius: 6px;
          border: 1px solid var(--trackting-border);
        }

        /* Protection Pill Badge */
        .protection-pill {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          padding: 6px 14px;
          border-radius: 30px;
          font-size: 0.74rem;
          font-weight: 800;
          letter-spacing: 0.5px;
          text-transform: uppercase;
          background: var(--trackting-green-glow);
          color: var(--trackting-green);
          border: 1px solid rgba(5, 214, 134, 0.35);
          box-shadow: 0 2px 10px var(--trackting-green-glow);
          white-space: nowrap;
          transition: all 0.3s ease;
        }

        .protection-pill.alarm {
          background: var(--trackting-red-glow);
          color: var(--trackting-red);
          border-color: rgba(239, 68, 68, 0.5);
          box-shadow: 0 0 16px var(--trackting-red-glow);
          animation: pulse-badge 1.1s infinite;
        }

        .protection-pill.disarmed {
          background: rgba(148, 163, 184, 0.1);
          color: var(--trackting-text-muted);
          border-color: rgba(148, 163, 184, 0.2);
          box-shadow: none;
        }

        @keyframes pulse-badge {
          0% { opacity: 1; }
          50% { opacity: 0.65; }
          100% { opacity: 1; }
        }

        .status-dot {
          width: 7px;
          height: 7px;
          border-radius: 50%;
          background: currentColor;
          box-shadow: 0 0 8px currentColor;
        }

        /* Emergency Theft Banner */
        .emergency-banner {
          display: none;
          background: linear-gradient(90deg, #DC2626 0%, #EF4444 100%);
          color: white;
          padding: 12px 18px;
          font-size: 0.8rem;
          font-weight: 800;
          letter-spacing: 0.3px;
          align-items: center;
          gap: 10px;
          box-shadow: inset 0 -2px 6px rgba(0,0,0,0.3);
        }

        .emergency-banner.active {
          display: flex;
        }

        .emergency-banner ha-icon {
          --mdc-icon-size: 20px;
          animation: bounce-icon 0.8s infinite alternate;
        }

        @keyframes bounce-icon {
          0% { transform: translateY(0); }
          100% { transform: translateY(-2px); }
        }

        /* Interactive Map */
        .map-wrapper {
          position: relative;
          width: 100%;
          height: ${mapHeight}px;
          background: #090F1C;
          overflow: hidden;
          border-top: 1px solid var(--trackting-border);
          border-bottom: 1px solid var(--trackting-border);
        }

        #trackting-map {
          width: 100%;
          height: 100%;
          z-index: 1;
        }

        .map-location-card {
          position: absolute;
          bottom: 12px;
          left: 14px;
          right: 14px;
          z-index: 10;
          background: rgba(11, 19, 34, 0.85);
          backdrop-filter: blur(16px);
          -webkit-backdrop-filter: blur(16px);
          border: 1px solid var(--trackting-border);
          border-radius: 14px;
          padding: 10px 14px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          font-size: 0.8rem;
          box-shadow: 0 6px 24px rgba(0, 0, 0, 0.5);
        }

        .location-info-left {
          display: flex;
          align-items: center;
          gap: 8px;
          overflow: hidden;
          white-space: nowrap;
          text-overflow: ellipsis;
        }

        .location-info-left ha-icon {
          --mdc-icon-size: 18px;
          color: var(--trackting-blue);
          flex-shrink: 0;
        }

        .location-text {
          font-weight: 600;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        .map-btn-center {
          position: absolute;
          top: 12px;
          right: 14px;
          z-index: 10;
          background: rgba(11, 19, 34, 0.85);
          backdrop-filter: blur(14px);
          -webkit-backdrop-filter: blur(14px);
          border: 1px solid var(--trackting-border);
          color: var(--trackting-text-main);
          width: 36px;
          height: 36px;
          border-radius: 10px;
          display: flex;
          align-items: center;
          justify-content: center;
          cursor: pointer;
          box-shadow: 0 4px 12px rgba(0,0,0,0.35);
          transition: all 0.2s ease;
        }

        .map-btn-center:hover {
          background: rgba(0, 163, 255, 0.25);
          color: var(--trackting-blue);
        }

        .map-btn-center ha-icon {
          --mdc-icon-size: 18px;
        }

        /* Telemetry Cards Grid */
        .telemetry-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
          gap: 10px;
          padding: 14px 18px 10px 18px;
        }

        .telemetry-card {
          background: var(--trackting-surface);
          border: 1px solid var(--trackting-border);
          border-radius: 16px;
          padding: 12px 14px;
          display: flex;
          flex-direction: column;
          gap: 5px;
          transition: transform 0.2s ease, background 0.2s ease, border-color 0.2s ease;
        }

        .telemetry-card:hover {
          background: var(--trackting-surface-hover);
          border-color: rgba(255, 255, 255, 0.15);
          transform: translateY(-2px);
        }

        .telemetry-top {
          display: flex;
          align-items: center;
          justify-content: space-between;
          font-size: 0.7rem;
          font-weight: 700;
          color: var(--trackting-text-muted);
          text-transform: uppercase;
          letter-spacing: 0.5px;
        }

        .telemetry-top ha-icon {
          --mdc-icon-size: 18px;
          color: var(--trackting-blue);
        }

        .telemetry-val {
          font-size: 1.15rem;
          font-weight: 800;
          letter-spacing: -0.3px;
          color: var(--trackting-text-main);
        }

        .telemetry-sub {
          font-size: 0.72rem;
          color: var(--trackting-text-muted);
          font-weight: 500;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }

        /* Battery Meter Bar */
        .battery-bar-track {
          width: 100%;
          height: 5px;
          border-radius: 3px;
          background: rgba(255, 255, 255, 0.1);
          overflow: hidden;
          margin-top: 4px;
        }

        .battery-bar-fill {
          height: 100%;
          border-radius: 3px;
          transition: width 0.4s ease, background 0.3s ease;
          background: var(--trackting-green);
        }

        /* Device Meta Bar (Hardware / Firmware / IMEI) */
        .device-meta-bar {
          margin: 4px 18px 12px 18px;
          padding: 10px 14px;
          background: rgba(0, 0, 0, 0.24);
          border: 1px dashed var(--trackting-border);
          border-radius: 12px;
          display: flex;
          align-items: center;
          justify-content: space-between;
          font-size: 0.74rem;
          color: var(--trackting-text-muted);
          flex-wrap: wrap;
          gap: 6px;
        }

        .meta-pill {
          display: flex;
          align-items: center;
          gap: 5px;
        }

        .meta-pill strong {
          color: var(--trackting-text-main);
          font-weight: 600;
        }

        /* Action Buttons */
        .actions-container {
          padding: 0 18px 16px 18px;
          display: flex;
          gap: 10px;
        }

        .btn-trackting {
          flex: 1;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 8px;
          padding: 11px 16px;
          border-radius: 14px;
          font-size: 0.82rem;
          font-weight: 700;
          border: 1px solid var(--trackting-border);
          background: rgba(255, 255, 255, 0.04);
          color: var(--trackting-text-main);
          text-decoration: none;
          cursor: pointer;
          transition: all 0.2s ease;
        }

        .btn-trackting:hover {
          background: rgba(255, 255, 255, 0.08);
          border-color: rgba(255, 255, 255, 0.2);
          transform: translateY(-1px);
        }

        .btn-trackting.primary {
          background: linear-gradient(135deg, #00A3FF 0%, #0077CC 100%);
          border: none;
          color: white;
          box-shadow: 0 4px 14px var(--trackting-blue-glow);
        }

        .btn-trackting.primary:hover {
          box-shadow: 0 6px 22px rgba(0, 163, 255, 0.6);
        }

        .btn-trackting ha-icon {
          --mdc-icon-size: 18px;
        }
      </style>

      <div class="trackting-wrapper">
        <!-- Top Trackting Brand Line -->
        <div class="brand-bar">
          <div class="brand-logo">
            <span class="brand-dot"></span>
            <span>TRACKTING</span>
          </div>
          <div class="brand-connection">
            <span id="conn-dot" class="conn-dot"></span>
            <span id="conn-status">Online</span>
          </div>
        </div>

        <!-- Vehicle & Status Header -->
        <div class="card-header">
          <div class="header-left">
            <div id="vehicle-avatar" class="vehicle-avatar">
              <ha-icon icon="${escapeHtml(icon)}"></ha-icon>
            </div>
            <div class="vehicle-titles">
              <h2 id="vehicle-title" class="vehicle-title">${escapeHtml(this._config.title || "Trackting GPS")}</h2>
              
              <!-- License plate container -->
              <div id="plate-slot">
                ${this._renderPlateHtml()}
              </div>
            </div>
          </div>

          <!-- Status badge -->
          ${this._config.show_status_badge !== false ? `
            <div id="protection-badge" class="protection-pill">
              <span class="status-dot"></span>
              <span id="protection-text">Protetto</span>
            </div>
          ` : ''}
        </div>

        <!-- Emergency Alert Banner -->
        <div id="emergency-banner" class="emergency-banner">
          <ha-icon icon="mdi:shield-alert"></ha-icon>
          <span>ALLARME IN CORSO: Rilevato movimento non autorizzato!</span>
        </div>

        <!-- Interactive Map -->
        ${this._config.show_map ? `
          <div class="map-wrapper">
            <div id="trackting-map"></div>
            <button id="btn-recenter" class="map-btn-center" title="Centra veicolo" type="button">
              <ha-icon icon="mdi:crosshairs-gps"></ha-icon>
            </button>
            <div class="map-location-card">
              <div class="location-info-left">
                <ha-icon icon="mdi:map-marker-radius"></ha-icon>
                <span id="map-address" class="location-text">In attesa coordinate GPS...</span>
              </div>
              <span id="map-time" style="color:var(--trackting-text-muted); font-size:0.75rem; flex-shrink:0;">--:--</span>
            </div>
          </div>
        ` : ''}

        <!-- Telemetry Cards Grid -->
        <div class="telemetry-grid">
          <!-- Tracker Battery -->
          ${this._config.show_battery !== false ? `
            <div class="telemetry-card">
              <div class="telemetry-top">
                <span>Batteria Tracker</span>
                <ha-icon id="icon-battery" icon="mdi:battery-high"></ha-icon>
              </div>
              <div id="val-battery" class="telemetry-val">-- %</div>
              <div class="battery-bar-track">
                <div id="bar-battery" class="battery-bar-fill" style="width: 0%;"></div>
              </div>
              <div id="sub-battery" class="telemetry-sub">In carica</div>
            </div>
          ` : ''}

          <!-- Wireless Keyfob Tag Battery -->
          ${this._config.show_beacon !== false ? `
            <div class="telemetry-card">
              <div class="telemetry-top">
                <span>Tag Portachiavi</span>
                <ha-icon id="icon-tag" icon="mdi:key-wireless"></ha-icon>
              </div>
              <div id="val-tag" class="telemetry-val">CARICA</div>
              <div id="sub-tag" class="telemetry-sub">Tag connesso</div>
            </div>
          ` : ''}

          <!-- GSM Cellular Signal -->
          ${this._config.show_gsm !== false ? `
            <div class="telemetry-card">
              <div class="telemetry-top">
                <span>Segnale GSM</span>
                <ha-icon id="icon-gsm" icon="mdi:signal-cellular-3"></ha-icon>
              </div>
              <div id="val-gsm" class="telemetry-val">--</div>
              <div class="telemetry-sub">eSIM Connessa</div>
            </div>
          ` : ''}

          <!-- Remaining Emergency Calls -->
          ${this._config.show_calls !== false ? `
            <div class="telemetry-card">
              <div class="telemetry-top">
                <span>Chiamate Allarme</span>
                <ha-icon icon="mdi:phone-alert"></ha-icon>
              </div>
              <div id="val-calls" class="telemetry-val">5</div>
              <div class="telemetry-sub">Disponibili</div>
            </div>
          ` : ''}

          <!-- Speed & Movement -->
          ${this._config.show_speed !== false ? `
            <div class="telemetry-card">
              <div class="telemetry-top">
                <span>Velocità</span>
                <ha-icon icon="mdi:speedometer"></ha-icon>
              </div>
              <div id="val-speed" class="telemetry-val">0 km/h</div>
              <div id="sub-movement" class="telemetry-sub">Veicolo fermo</div>
            </div>
          ` : ''}

          <!-- Last Fix Timestamp -->
          ${this._config.show_last_seen !== false ? `
            <div class="telemetry-card">
              <div class="telemetry-top">
                <span>Ultimo Fix</span>
                <ha-icon icon="mdi:clock-check-outline"></ha-icon>
              </div>
              <div id="val-lastseen" class="telemetry-val" style="font-size:0.95rem;">--:--</div>
              <div id="sub-lastseen" class="telemetry-sub">Sincronizzato</div>
            </div>
          ` : ''}

          <!-- Extra Custom Entities Container -->
          <div id="extra-cards-slot" style="display: contents;"></div>
        </div>

        <!-- Device Meta Bar (Hardware / Firmware / IMEI) -->
        ${this._config.show_device_info !== false ? `
          <div class="device-meta-bar">
            <div class="meta-pill">ID: <strong id="meta-devid">${escapeHtml(this._config.device_id || extractTracktingDeviceId(this._config.entity, {}) || '--')}</strong></div>
            <div class="meta-pill">Modello: <strong id="meta-model">SAV3</strong></div>
            <div class="meta-pill">Firmware: <strong id="meta-fw">v1.1.5</strong></div>
            <div class="meta-pill">eSIM: <strong id="meta-esim">Attiva</strong></div>
          </div>
        ` : ''}

        <!-- Quick Action Buttons -->
        ${this._config.show_actions !== false ? `
          <div class="actions-container">
            <a id="btn-maps" class="btn-trackting primary" target="_blank" rel="noopener">
              <ha-icon icon="mdi:directions"></ha-icon>
              <span>Indicazioni</span>
            </a>
            <button id="btn-refresh" class="btn-trackting" type="button">
              <ha-icon icon="mdi:refresh"></ha-icon>
              <span>Aggiorna</span>
            </button>
          </div>
        ` : ''}
      </div>
    `;

    // Bind action listeners
    const refreshBtn = this.shadowRoot.getElementById("btn-refresh");
    if (refreshBtn) {
      refreshBtn.addEventListener("click", () => this._handleRefresh());
    }

    const recenterBtn = this.shadowRoot.getElementById("btn-recenter");
    if (recenterBtn) {
      recenterBtn.addEventListener("click", () => this._recenterMap());
    }

    this._rendered = true;
  }

  _renderPlateHtml(overridePlate = "") {
    if (!this._config || !this._config.show_plate) return "";
    const plate = overridePlate || this._config.plate || "";
    if (!plate) return "";

    const style = this._config.plate_style || "italian";

    const safePlate = escapeHtml(plate);

    if (style === "italian") {
      return `
        <div class="plate-container">
          <div class="plate-eu-strip">
            <svg width="12" height="12" viewBox="0 0 100 100">
              <circle cx="50" cy="50" r="42" fill="none" stroke="#FFCC00" stroke-width="6" stroke-dasharray="10 12"/>
            </svg>
            <span class="country">I</span>
          </div>
          <div class="plate-number-box">${safePlate}</div>
          <div class="plate-right-strip">
            <div class="circle"></div>
          </div>
        </div>
      `;
    }

    return `<span class="plate-badge-minimal">${safePlate}</span>`;
  }

  _initMap() {
    if (!this._config.show_map || !this._leafletLoaded || !this.shadowRoot) return;
    const mapEl = this.shadowRoot.getElementById("trackting-map");
    if (!mapEl || this._map) return;

    const startLat = (this._lastCoords && this._lastCoords.lat) || 41.9028;
    const startLng = (this._lastCoords && this._lastCoords.lng) || 12.4964;

    this._map = L.map(mapEl, {
      zoomControl: false,
      attributionControl: false,
    }).setView([startLat, startLng], this._config.zoom || 16);

    // Map Tile Theme: Esri ArcGIS World Tiles (fast CloudFront CDN, free, no API key needed, never blocked)
    const tileTheme = this._config.map_theme || "dark";
    let tileUrl = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}";
    let maxZoom = 16;
    if (tileTheme === "light") {
      tileUrl = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";
      maxZoom = 19;
    }

    L.tileLayer(tileUrl, {
      maxZoom: maxZoom,
      attribution: "Tiles &copy; Esri",
    }).addTo(this._map);

    setTimeout(() => {
      if (this._map) this._map.invalidateSize();
    }, 250);

    // Official Trackting Glowing Vehicle Pin Icon
    const customIcon = L.divIcon({
      className: "trackting-vehicle-pin",
      html: `
        <div style="
          width: 44px;
          height: 44px;
          background: linear-gradient(135deg, #00A3FF 0%, #0066CC 100%);
          border: 3px solid #FFFFFF;
          border-radius: 50%;
          box-shadow: 0 4px 20px rgba(0, 163, 255, 0.85);
          display: flex;
          align-items: center;
          justify-content: center;
          color: white;
        ">
          <svg style="width:24px;height:24px" viewBox="0 0 24 24">
            <path fill="currentColor" d="M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,4A8,8 0 0,1 20,12A8,8 0 0,1 12,20A8,8 0 0,1 4,12A8,8 0 0,1 12,4M12,6A6,6 0 0,0 6,12A6,6 0 0,0 12,18A6,6 0 0,0 18,12A6,6 0 0,0 12,6M12,8A4,4 0 0,1 16,12A4,4 0 0,1 12,16A4,4 0 0,1 8,12A4,4 0 0,1 12,8Z"/>
          </svg>
        </div>
      `,
      iconSize: [44, 44],
      iconAnchor: [22, 22],
    });

    this._marker = L.marker([startLat, startLng], { icon: customIcon }).addTo(this._map);

    if (this._lastCoords) {
      this._updateMapPosition(this._lastCoords.lat, this._lastCoords.lng);
    }
  }

  _recenterMap() {
    if (this._map && this._lastCoords && this._lastCoords.lat != null && this._lastCoords.lng != null) {
      this._map.flyTo([this._lastCoords.lat, this._lastCoords.lng], this._config.zoom || 16);
    }
  }

  _updateMapPosition(lat, lng) {
    if (!this._map || !this._marker || lat == null || lng == null) return;
    this._marker.setLatLng([lat, lng]);
    this._map.panTo([lat, lng], { animate: true });
  }

  _resolveSensors(entityId, attrs) {
    if (!this._hass || !entityId) return {};
    // Only use cached resolution if sensors were previously found
    if (this._resolvedSensors && this._resolvedEntityId === entityId && Object.keys(this._resolvedSensors).length > 0) {
      return this._resolvedSensors;
    }

    const rawId = entityId.replace(/^device_tracker\./, "");
    const basePrefix = rawId.replace(/_(posizione|tracker|gps|device_tracker)$/i, "").toLowerCase();
    const devId = (attrs.device_id || attrs.idDevice || extractTracktingDeviceId(entityId, attrs) || "").toLowerCase();
    const nameWords = (attrs.friendly_name || "").toLowerCase()
      .replace(/[^a-z0-9]/g, " ").split(" ")
      .filter(w => w.length > 2 && !["posizione", "tracker", "gps", "device"].includes(w));

    const matchesDevice = (id) => {
      const idLower = id.toLowerCase();
      if (basePrefix && idLower.includes(basePrefix)) return true;
      if (devId && devId.length > 4 && idLower.includes(devId)) return true;
      for (const w of nameWords) {
        if (idLower.includes(w)) return true;
      }
      return false;
    };

    const res = {};
    for (const id of Object.keys(this._hass.states)) {
      if (!matchesDevice(id)) continue;
      const idLower = id.toLowerCase();
      if (!res.battery && id.startsWith("sensor.") && (idLower.includes("batteria") || idLower.includes("battery"))) {
        res.battery = id;
      } else if (!res.alarm && id.startsWith("binary_sensor.") && (idLower.includes("allarme") || idLower.includes("alarm"))) {
        res.alarm = id;
      } else if (!res.armed && id.startsWith("binary_sensor.") && (idLower.includes("protezione") || idLower.includes("armed"))) {
        res.armed = id;
      } else if (!res.beacon && id.startsWith("binary_sensor.") && (idLower.includes("tag") || idLower.includes("beacon") || idLower.includes("portachiavi"))) {
        res.beacon = id;
      } else if (!res.gsm && id.startsWith("sensor.") && (idLower.includes("gsm") || idLower.includes("segnale") || idLower.includes("signal"))) {
        res.gsm = id;
      } else if (!res.calls && id.startsWith("sensor.") && (idLower.includes("chiamat") || idLower.includes("calls"))) {
        res.calls = id;
      } else if (!res.speed && id.startsWith("sensor.") && (idLower.includes("velocita") || idLower.includes("speed"))) {
        res.speed = id;
      }
    }

    this._resolvedEntityId = entityId;
    this._resolvedSensors = res;
    return res;
  }

  _updateCard() {
    if (!this._hass || !this._config) return;
    const root = this.shadowRoot;
    if (!root) return;

    const entityId = this._config.entity;
    const trackerState = this._hass.states[entityId];
    const attrs = (trackerState && trackerState.attributes) || {};
    const resolved = this._resolveSensors(entityId, attrs);

    // 1. Vehicle Title & Plate
    let title = this._config.title;
    if (!title && (attrs.device_name || attrs.friendly_name)) {
      title = (attrs.device_name || attrs.friendly_name).replace(/\s*(posizione|tracker|gps|device_tracker)\s*$/i, "").trim();
    }
    title = title || "Trackting GPS";
    const titleEl = root.getElementById("vehicle-title");
    if (titleEl) titleEl.textContent = title;

    let plateVal = this._config.plate || attrs.targa || attrs.plate || (attrs.raw && attrs.raw.targa) || "";
    if (!plateVal && this._hass && this._hass.states) {
      const basePrefix = String(entityId).replace(/^(device_tracker|sensor|binary_sensor)\./, "").replace(/_(posizione|tracker|gps|device_tracker)$/i, "").toLowerCase();
      for (const [k, s] of Object.entries(this._hass.states)) {
        if (k.toLowerCase().includes(basePrefix)) {
          const sa = s.attributes || {};
          const p = sa.targa || sa.plate || (sa.raw && sa.raw.targa);
          if (p) {
            plateVal = String(p).trim();
            break;
          }
        }
      }
    }
    const plateSlot = root.getElementById("plate-slot");
    if (plateSlot && plateVal !== this._currentPlate) {
      this._currentPlate = plateVal;
      plateSlot.innerHTML = this._renderPlateHtml(plateVal);
    }

    // 2. Avatar & Alarm State
    const avatarEl = root.getElementById("vehicle-avatar");
    const isAlarm = (
      attrs.is_alarm ||
      attrs.isAllarme ||
      (this._config.alarm_sensor && this._hass.states[this._config.alarm_sensor]?.state === "on") ||
      (!this._config.alarm_sensor && resolved.alarm && this._hass.states[resolved.alarm]?.state === "on")
    );
    const isArmed = (
      attrs.is_armed !== false &&
      attrs.isArmed !== false &&
      (!this._config.armed_sensor || this._hass.states[this._config.armed_sensor]?.state !== "off") &&
      (this._config.armed_sensor || !resolved.armed || this._hass.states[resolved.armed]?.state !== "off")
    );

    const protectionBadge = root.getElementById("protection-badge");
    const protectionText = root.getElementById("protection-text");
    const emergencyBanner = root.getElementById("emergency-banner");

    if (isAlarm) {
      if (avatarEl) avatarEl.classList.add("alarm-active");
      if (protectionBadge) protectionBadge.className = "protection-pill alarm";
      if (protectionText) protectionText.textContent = "Allarme";
      if (emergencyBanner) emergencyBanner.classList.add("active");
    } else if (isArmed) {
      if (avatarEl) avatarEl.classList.remove("alarm-active");
      if (protectionBadge) protectionBadge.className = "protection-pill";
      if (protectionText) protectionText.textContent = "Protetto";
      if (emergencyBanner) emergencyBanner.classList.remove("active");
    } else {
      if (avatarEl) avatarEl.classList.remove("alarm-active");
      if (protectionBadge) protectionBadge.className = "protection-pill disarmed";
      if (protectionText) protectionText.textContent = "Non Protetto";
      if (emergencyBanner) emergencyBanner.classList.remove("active");
    }

    // 3. Online Status Dot
    const isOnline = attrs.online !== false && attrs.isAttivo !== false;
    const connDot = root.getElementById("conn-dot");
    const connStatus = root.getElementById("conn-status");
    if (connDot && connStatus) {
      connDot.style.background = isOnline ? "var(--trackting-green)" : "var(--trackting-red)";
      connStatus.textContent = isOnline ? "Online" : "Offline";
    }

    // 4. Battery Tracker
    const batteryVal = (
      (this._config.battery_sensor && this._hass.states[this._config.battery_sensor]?.state) ||
      attrs.battery ||
      attrs.batteriaLevel ||
      (resolved.battery && this._hass.states[resolved.battery]?.state)
    );
    if (batteryVal != null && !isNaN(batteryVal)) {
      const bInt = parseInt(batteryVal, 10);
      const bEl = root.getElementById("val-battery");
      const bBar = root.getElementById("bar-battery");
      const bSub = root.getElementById("sub-battery");
      if (bEl) bEl.textContent = `${bInt}%`;
      if (bBar) {
        bBar.style.width = `${Math.min(100, Math.max(0, bInt))}%`;
        if (bInt <= 20) {
          bBar.style.background = "var(--trackting-red)";
          if (bSub) bSub.textContent = "Batteria quasi scarica";
        } else if (bInt <= 45) {
          bBar.style.background = "var(--trackting-amber)";
          if (bSub) bSub.textContent = "Autonomia media";
        } else {
          bBar.style.background = "var(--trackting-green)";
          if (bSub) bSub.textContent = "Autonomia ottimale";
        }
      }
    }

    // 5. Wireless Keyfob Tag
    const tagLow = (
      (this._config.beacon_battery_sensor && this._hass.states[this._config.beacon_battery_sensor]?.state === "on") ||
      attrs.batteria_tag_bassa ||
      attrs.batteriaBeaconLow ||
      (!this._config.beacon_battery_sensor && resolved.beacon && this._hass.states[resolved.beacon]?.state === "on")
    );
    const valTag = root.getElementById("val-tag");
    const subTag = root.getElementById("sub-tag");
    const iconTag = root.getElementById("icon-tag");
    if (valTag && subTag) {
      if (tagLow) {
        valTag.textContent = "SCARICA";
        valTag.style.color = "var(--trackting-red)";
        subTag.textContent = "Sostituire CR2032";
        if (iconTag) iconTag.style.color = "var(--trackting-red)";
      } else {
        valTag.textContent = "CARICA";
        valTag.style.color = "var(--trackting-green)";
        subTag.textContent = "Tag connesso";
        if (iconTag) iconTag.style.color = "var(--trackting-blue)";
      }
    }

    // 6. GSM Signal
    const gsmVal = (
      (this._config.gsm_sensor && this._hass.states[this._config.gsm_sensor]?.state) ||
      attrs.segnale_gsm ||
      attrs.segnaleGsm ||
      (resolved.gsm && this._hass.states[resolved.gsm]?.state)
    );
    const gsmEl = root.getElementById("val-gsm");
    if (gsmEl && gsmVal != null) {
      gsmEl.textContent = `${gsmVal} / 31`;
    }

    // 7. Emergency Calls Left
    const callsVal = (
      (this._config.remaining_calls_sensor && this._hass.states[this._config.remaining_calls_sensor]?.state) ||
      attrs.chiamate_rimanenti ||
      attrs.nChiamateRimanenti ||
      (resolved.calls && this._hass.states[resolved.calls]?.state)
    );
    const callsEl = root.getElementById("val-calls");
    if (callsEl && callsVal != null) {
      callsEl.textContent = callsVal;
    }

    // 8. Speed & Movement
    const speed = (
      (this._config.speed_sensor && this._hass.states[this._config.speed_sensor]?.state) ||
      attrs.speed ||
      (resolved.speed && this._hass.states[resolved.speed]?.state) ||
      0
    );
    const speedFloat = parseFloat(speed) || 0;
    const speedEl = root.getElementById("val-speed");
    const moveEl = root.getElementById("sub-movement");
    const isMoving = speedFloat > 2 || attrs.is_moving;
    if (speedEl) speedEl.textContent = `${speedFloat.toFixed(0)} km/h`;
    if (moveEl) {
      moveEl.textContent = isMoving ? "In movimento" : "Veicolo fermo";
      moveEl.style.color = isMoving ? "var(--trackting-blue)" : "var(--trackting-text-muted)";
    }

    // 9. Last Seen & GPS Fix Timestamp
    const lastSeen = (
      (this._config.last_seen_sensor && this._hass.states[this._config.last_seen_sensor]?.state) ||
      attrs.last_seen ||
      attrs.dataUltimoMessaggio ||
      (trackerState && trackerState.last_updated)
    );
    const fixTimestamp = attrs.last_telemetry_at || lastSeen;
    const lastSeenEl = root.getElementById("val-lastseen");
    const lastSeenSub = root.getElementById("sub-lastseen");
    const mapTimeEl = root.getElementById("map-time");
    if (lastSeen) {
      try {
        const d = new Date(lastSeen);
        const rel = this._formatRelativeTime(d);
        const timeStr = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        if (lastSeenEl) lastSeenEl.textContent = timeStr;
        if (lastSeenSub) lastSeenSub.textContent = rel;
      } catch (e) {}
    }
    if (fixTimestamp && mapTimeEl) {
      try {
        const fixDate = new Date(fixTimestamp);
        mapTimeEl.textContent = this._formatFixTimestamp(fixDate);
      } catch (e) {}
    }

    // 10. Device Hardware Meta Bar
    const devId = (
      this._config.device_id ||
      extractTracktingDeviceId(entityId, attrs, this._hass) ||
      "--"
    );
    const metaDevId = root.getElementById("meta-devid");
    if (metaDevId) metaDevId.textContent = devId;

    const metaModel = root.getElementById("meta-model");
    if (metaModel) metaModel.textContent = attrs.model || attrs.deviceTipo || "SAV3";

    const metaFw = root.getElementById("meta-fw");
    if (metaFw) metaFw.textContent = attrs.firmwareVersion ? `v${attrs.firmwareVersion}` : "v1.1.5";

    // 11. GPS Location & Map Center
    const lat = attrs.latitude;
    const lng = attrs.longitude;
    const mapAddress = root.getElementById("map-address");
    const btnMaps = root.getElementById("btn-maps");

    if (lat != null && lng != null) {
      if (mapAddress) mapAddress.textContent = attrs.address || `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
      if (btnMaps) {
        btnMaps.href = `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;
      }
      this._lastCoords = { lat, lng };
      this._updateMapPosition(lat, lng);
    } else {
      if (mapAddress) mapAddress.textContent = "Coordinate in sincronizzazione...";
      if (btnMaps) {
        btnMaps.href = "https://www.google.com/maps";
      }
    }

    // 12. Render Extra Custom Entities / Attributes
    this._renderExtraCards();
  }

  _renderExtraCards() {
    const root = this.shadowRoot;
    if (!root) return;
    const slot = root.getElementById("extra-cards-slot");
    if (!slot) return;

    const extras = this._config.extra_entities || [];
    if (!Array.isArray(extras) || extras.length === 0) {
      slot.innerHTML = "";
      return;
    }

    let html = "";
    for (const item of extras) {
      let entId = typeof item === "string" ? item : item.entity;
      if (!entId) continue;

      const entState = this._hass.states[entId];
      const name = (typeof item === "object" && item.name) || (entState && entState.attributes?.friendly_name) || entId;
      const icon = (typeof item === "object" && item.icon) || (entState && entState.attributes?.icon) || "mdi:information-outline";
      const unit = (typeof item === "object" && item.unit) || (entState && entState.attributes?.unit_of_measurement) || "";
      const val = entState ? `${entState.state}${unit ? " " + unit : ""}` : "--";
      const sub = (typeof item === "object" && item.sub) || entId;

      html += `
        <div class="telemetry-card">
          <div class="telemetry-top">
            <span>${escapeHtml(name)}</span>
            <ha-icon icon="${escapeHtml(icon)}"></ha-icon>
          </div>
          <div class="telemetry-val">${escapeHtml(val)}</div>
          <div class="telemetry-sub">${escapeHtml(sub)}</div>
        </div>
      `;
    }

    slot.innerHTML = html;
  }

  _handleRefresh() {
    if (!this._hass || !this._config?.entity) return;
    this._hass.callService("homeassistant", "update_entity", {
      entity_id: this._config.entity,
    });
    const refreshBtn = this.shadowRoot.getElementById("btn-refresh");
    if (refreshBtn) {
      refreshBtn.style.transform = "rotate(180deg)";
      setTimeout(() => { refreshBtn.style.transform = "none"; }, 350);
    }
  }

  getCardSize() {
    return 4;
  }
}

/**
 * Visual Editor for Trackting Card in Lovelace UI
 * Supports full auto-discovery and automatic precompilation of vehicle identity and sensors.
 */
class TracktingCardEditor extends HTMLElement {
  constructor() {
    super();
    this._config = null;
    this._hass = null;
    this._rendered = false;
  }

  setConfig(config) {
    this._config = config || {};
    this._render();
    if (this._hass) {
      this._populateOptions();
      this._checkInitialAutofill();
    }
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._config) {
      // Home Assistant sets hass BEFORE calling setConfig.
      // Do not attempt to render or read this._config yet!
      return;
    }
    if (!this._rendered) {
      this._render();
      this._checkInitialAutofill();
    }
    this._populateOptions();
  }

  _populateOptions() {
    if (!this._hass || !this._hass.states || !this._config) return;
    const states = this._hass.states;
    const cfg = this._config;

    const select = this.querySelector("#entity_select");
    if (select) {
      const currentVal = this.querySelector("#entity")?.value.trim() || cfg.entity || "";
      const trackers = Object.keys(states).filter(k => k.startsWith("device_tracker."));
      const trackersKey = trackers.join(",");

      // Prevent rebuilding select DOM on every state tick if tracker list is unchanged
      if (this._lastTrackersKey !== trackersKey || select.options.length <= 1) {
        this._lastTrackersKey = trackersKey;

        trackers.sort((a, b) => {
          const aTrackting = a.includes("trackting") || states[a]?.attributes?.targa || states[a]?.attributes?.is_armed !== undefined;
          const bTrackting = b.includes("trackting") || states[b]?.attributes?.targa || states[b]?.attributes?.is_armed !== undefined;
          if (aTrackting && !bTrackting) return -1;
          if (!aTrackting && bTrackting) return 1;
          return a.localeCompare(b);
        });

        let optionsHtml = `<option value="">-- Seleziona un veicolo / tracker --</option>`;
        let hasCurrentInList = false;

        for (const id of trackers) {
          const st = states[id];
          const fn = st?.attributes?.friendly_name || id;
          const isTrackting = id.includes("trackting") || st?.attributes?.targa || st?.attributes?.is_armed !== undefined;
          const badge = isTrackting ? " [Trackting]" : "";
          const selected = currentVal === id ? "selected" : "";
          if (selected) hasCurrentInList = true;
          const safeId = escapeHtml(id);
          optionsHtml += `<option value="${safeId}" ${selected}>${escapeHtml(fn)} (${safeId})${badge}</option>`;
        }

        if (currentVal && !hasCurrentInList) {
          const safeCurrent = escapeHtml(currentVal);
          optionsHtml += `<option value="${safeCurrent}" selected>${safeCurrent} (Personalizzato)</option>`;
        }

        select.innerHTML = optionsHtml;
      }

      if (currentVal && select.value !== currentVal) {
        select.value = currentVal;
      }
    }

    this._populateDatalists();
  }

  _populateDatalists() {
    if (!this._hass || !this._hass.states) return;
    const states = this._hass.states;
    const all = Object.keys(states);

    // Skip heavy datalist re-generation if states count hasn't changed
    if (this._lastStatesCount === all.length && this._datalistsPopulated) return;
    this._lastStatesCount = all.length;
    this._datalistsPopulated = true;

    const fillList = (listId, filterFn) => {
      const listEl = this.querySelector(`#${listId}`);
      if (!listEl) return;
      const filtered = all.filter(filterFn);
      listEl.innerHTML = filtered.map(id => {
        const fn = states[id]?.attributes?.friendly_name;
        const safeId = escapeHtml(id);
        const safeLabel = fn ? `${escapeHtml(fn)} (${safeId})` : safeId;
        return `<option value="${safeId}">${safeLabel}</option>`;
      }).join("");
    };

    fillList("list-battery", id => id.startsWith("sensor.") && (id.includes("batter") || states[id]?.attributes?.device_class === "battery"));
    fillList("list-alarm", id => id.startsWith("binary_sensor.") && (id.includes("alarm") || id.includes("allarme")));
    fillList("list-armed", id => id.startsWith("binary_sensor.") && (id.includes("armed") || id.includes("protezione")));
    fillList("list-beacon", id => id.startsWith("binary_sensor.") && (id.includes("tag") || id.includes("beacon") || id.includes("portachiavi")));
    fillList("list-gsm", id => id.startsWith("sensor.") && (id.includes("gsm") || id.includes("signal") || id.includes("segnale")));
    fillList("list-calls", id => id.startsWith("sensor.") && (id.includes("chiamat") || id.includes("call")));
    fillList("list-speed", id => id.startsWith("sensor.") && (id.includes("velocita") || id.includes("speed") || states[id]?.attributes?.device_class === "speed"));
  }

  _checkInitialAutofill() {
    if (!this._config || !this._hass || !this._hass.states) return;
    const cur = (this._config.entity || "").trim();
    if (!cur || cur === "device_tracker.trackting_tracker" || cur === "device_tracker.moto") {
      const trackers = Object.keys(this._hass.states).filter(k => k.startsWith("device_tracker."));
      const tracktingTracker = trackers.find(id => {
        const st = this._hass.states[id];
        return id.includes("trackting") || st?.attributes?.targa || st?.attributes?.plate || st?.attributes?.is_armed !== undefined;
      }) || trackers[0];

      if (tracktingTracker) {
        const select = this.querySelector("#entity_select");
        if (select) select.value = tracktingTracker;
        this._onEntitySelected(tracktingTracker, true);
      }
    } else {
      const st = this._hass.states[cur];
      if (st) {
        const attrs = st.attributes || {};
        const devIdIn = this.querySelector("#device_id");
        if (devIdIn && (!devIdIn.value || devIdIn.value === "TKTG000000")) {
          devIdIn.value = extractTracktingDeviceId(cur, attrs);
        }
        const plateIn = this.querySelector("#plate");
        const foundPlate = (attrs.targa || attrs.plate || (attrs.raw && attrs.raw.targa) || "").trim();
        if (plateIn && (!plateIn.value || plateIn.value === "AB123CD") && foundPlate) {
          plateIn.value = foundPlate;
        }
        const titleIn = this.querySelector("#title");
        const foundTitle = (attrs.device_name || attrs.friendly_name || "").replace(/\s*(posizione|tracker|gps|device_tracker)\s*$/i, "").trim();
        if (titleIn && (!titleIn.value || titleIn.value === "La Mia Moto") && foundTitle) {
          titleIn.value = foundTitle;
        }
      }
    }
  }

  _onEntitySelected(entityId, isAuto = false) {
    if (!entityId || !this._hass || !this._hass.states) return;
    const st = this._hass.states[entityId];
    if (!st) return;
    const attrs = st.attributes || {};

    // 1. Vehicle Title: clean suffix
    let title = (attrs.device_name || attrs.friendly_name || attrs.name || (attrs.raw && attrs.raw.friendlyName) || "").trim();
    title = title.replace(/\s*(posizione|tracker|gps|device_tracker)\s*$/i, "").trim();
    if (!title) title = "Trackting GPS";

    // 2. Plate: from attributes
    let plate = (
      attrs.targa ||
      attrs.plate ||
      attrs.license_plate ||
      attrs.plate_number ||
      (attrs.raw && attrs.raw.targa) ||
      ""
    ).trim();

    // 3. Hardware Device ID: auto-detect from attributes or entity ID
    let detectedDevId = extractTracktingDeviceId(entityId, attrs, this._hass);

    // Cross-search across sibling sensors in this._hass.states if still empty
    if ((!plate || !detectedDevId) && this._hass && this._hass.states) {
      const basePrefix = String(entityId).replace(/^(device_tracker|sensor|binary_sensor)\./, "").replace(/_(posizione|tracker|gps|device_tracker)$/i, "").toLowerCase();
      for (const [k, s] of Object.entries(this._hass.states)) {
        if (k.toLowerCase().includes(basePrefix)) {
          const sa = s.attributes || {};
          if (!plate) {
            const p = sa.targa || sa.plate || sa.license_plate || (sa.raw && sa.raw.targa);
            if (p) plate = String(p).trim();
          }
          if (!detectedDevId) {
            const did = sa.device_id || sa.idDevice || sa.deviceId || sa.serial || (sa.raw && sa.raw.idDevice);
            if (did) detectedDevId = String(did).toUpperCase();
          }
        }
      }
    }

    // 4. Vehicle Type: smart inference
    let vType = "scooter";
    const nameSearch = (title + " " + (attrs.model || "")).toLowerCase();
    if (/moto|motorcycle|ducati|bmw|yamaha|kawasaki|ktm|harley|triumph|monster|gs/i.test(nameSearch) && !/sh|scooter|vespa/i.test(nameSearch)) {
      vType = "moto";
    } else if (/sh|scooter|vespa|beverly|tmax|xadv|x-adv|forza|liberty|medley|burgman|kymco|sym/i.test(nameSearch)) {
      vType = "scooter";
    } else if (/auto|car|golf|fiat|audi|bmw|mercedes|toyota|ford|alfa|jeep|renault|peugeot/i.test(nameSearch)) {
      vType = "car";
    } else if (/bici|bike|ebike|bicicletta/i.test(nameSearch)) {
      vType = "bike";
    } else if (/van|camper|furgone|ducato|transit/i.test(nameSearch)) {
      vType = "van";
    }

    // 5. Auto-discover sensors in Home Assistant
    const sensors = this._discoverSensors(entityId, attrs);

    // Apply values to inputs
    const entityIn = this.querySelector("#entity");
    if (entityIn) entityIn.value = entityId;

    const titleIn = this.querySelector("#title");
    if (titleIn) {
      if (title && title !== "Trackting GPS") {
        titleIn.value = title;
      } else if (!titleIn.value || titleIn.value === "La Mia Moto" || isAuto) {
        titleIn.value = title;
      }
    }

    const plateIn = this.querySelector("#plate");
    if (plateIn) {
      if (plate) {
        plateIn.value = plate;
      } else if (!plateIn.value || plateIn.value === "AB123CD") {
        plateIn.value = "";
      }
    }

    const devIdIn = this.querySelector("#device_id");
    if (devIdIn) {
      if (detectedDevId) {
        devIdIn.value = detectedDevId;
      } else if (!devIdIn.value || devIdIn.value === "TKTG000000") {
        devIdIn.value = "";
      }
    }

    const vTypeSel = this.querySelector("#vehicle_type");
    if (vTypeSel) vTypeSel.value = vType;

    if (sensors.battery) {
      const el = this.querySelector("#battery_sensor");
      if (el) el.value = sensors.battery;
    }
    if (sensors.alarm) {
      const el = this.querySelector("#alarm_sensor");
      if (el) el.value = sensors.alarm;
    }
    if (sensors.armed) {
      const el = this.querySelector("#armed_sensor");
      if (el) el.value = sensors.armed;
    }
    if (sensors.beacon) {
      const el = this.querySelector("#beacon_battery_sensor");
      if (el) el.value = sensors.beacon;
    }
    if (sensors.gsm) {
      const el = this.querySelector("#gsm_sensor");
      if (el) el.value = sensors.gsm;
    }
    if (sensors.calls) {
      const el = this.querySelector("#remaining_calls_sensor");
      if (el) el.value = sensors.calls;
    }
    if (sensors.speed) {
      const el = this.querySelector("#speed_sensor");
      if (el) el.value = sensors.speed;
    }

    // Confirmation banner
    const banner = this.querySelector("#autofill-banner");
    const bannerMsg = this.querySelector("#autofill-msg");
    if (banner && bannerMsg) {
      const idInfo = detectedDevId ? ` (ID: ${detectedDevId})` : "";
      const plateInfo = plate ? ` [Targa: ${plate}]` : "";
      bannerMsg.textContent = `Veicolo "${title}"${idInfo}${plateInfo} rilevato: targa e sensori precompilati in automatico!`;
      banner.style.display = "flex";
    }

    this._valueChanged();
  }

  _discoverSensors(entityId, attrs) {
    if (!this._hass || !this._hass.states) return {};
    const rawId = entityId.replace(/^device_tracker\./, "");
    const basePrefix = rawId.replace(/_(posizione|tracker|gps|device_tracker)$/i, "").toLowerCase();
    const devId = (extractTracktingDeviceId(entityId, attrs) || "").toLowerCase();
    const nameWords = (attrs.friendly_name || "").toLowerCase()
      .replace(/[^a-z0-9]/g, " ").split(" ")
      .filter(w => w.length > 2 && !["posizione", "tracker", "gps", "device"].includes(w));

    const matchesDevice = (id) => {
      const idLower = id.toLowerCase();
      if (basePrefix && idLower.includes(basePrefix)) return true;
      if (devId && devId.length >= 4 && idLower.includes(devId)) return true;
      for (const w of nameWords) {
        if (idLower.includes(w)) return true;
      }
      return false;
    };

    const res = {};
    for (const id of Object.keys(this._hass.states)) {
      if (!matchesDevice(id)) continue;
      const idLower = id.toLowerCase();
      if (!res.battery && id.startsWith("sensor.") && (idLower.includes("batteria") || idLower.includes("battery"))) {
        res.battery = id;
      } else if (!res.alarm && id.startsWith("binary_sensor.") && (idLower.includes("allarme") || idLower.includes("alarm"))) {
        res.alarm = id;
      } else if (!res.armed && id.startsWith("binary_sensor.") && (idLower.includes("protezione") || idLower.includes("armed"))) {
        res.armed = id;
      } else if (!res.beacon && id.startsWith("binary_sensor.") && (idLower.includes("tag") || idLower.includes("beacon") || idLower.includes("portachiavi"))) {
        res.beacon = id;
      } else if (!res.gsm && id.startsWith("sensor.") && (idLower.includes("gsm") || idLower.includes("segnale") || idLower.includes("signal"))) {
        res.gsm = id;
      } else if (!res.calls && id.startsWith("sensor.") && (idLower.includes("chiamat") || idLower.includes("calls"))) {
        res.calls = id;
      } else if (!res.speed && id.startsWith("sensor.") && (idLower.includes("velocita") || idLower.includes("speed"))) {
        res.speed = id;
      }
    }
    return res;
  }

  _render() {
    this._rendered = true;
    const cfg = this._config || {};

    this.innerHTML = `
      <style>
        .editor-container {
          display: flex;
          flex-direction: column;
          gap: 14px;
          font-family: var(--ha-card-font-family, inherit);
        }
        .section-header {
          font-size: 0.95rem;
          font-weight: 700;
          color: var(--primary-color, #00A3FF);
          border-bottom: 2px solid var(--divider-color, rgba(0, 163, 255, 0.2));
          padding-bottom: 4px;
          margin-top: 10px;
          display: flex;
          align-items: center;
          gap: 6px;
        }
        .field-row {
          display: flex;
          flex-direction: column;
          gap: 4px;
        }
        label {
          font-size: 0.85rem;
          font-weight: 600;
          color: var(--primary-text-color, #1e293b);
        }
        input, select, textarea {
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #cbd5e1);
          background: var(--card-background-color, #ffffff);
          color: var(--primary-text-color, #0f172a);
          font-size: 0.9rem;
        }
        .toggle-grid {
          display: grid;
          grid-template-columns: 1fr 1fr;
          gap: 10px;
          background: rgba(0,0,0,0.03);
          padding: 10px;
          border-radius: 10px;
        }
        .toggle-item {
          display: flex;
          align-items: center;
          gap: 8px;
          font-size: 0.85rem;
        }
        .toggle-item input[type="checkbox"] {
          width: 16px;
          height: 16px;
          cursor: pointer;
        }
        .help-text {
          font-size: 0.75rem;
          color: var(--secondary-text-color, #64748b);
          margin-top: -2px;
        }
        .btn-autofill {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          background: linear-gradient(135deg, #00A3FF 0%, #0077CC 100%);
          color: white;
          border: none;
          border-radius: 8px;
          padding: 8px 14px;
          font-size: 0.82rem;
          font-weight: 700;
          cursor: pointer;
          transition: all 0.2s ease;
          box-shadow: 0 2px 8px rgba(0, 163, 255, 0.3);
          white-space: nowrap;
        }
        .btn-autofill:hover {
          box-shadow: 0 4px 14px rgba(0, 163, 255, 0.5);
          transform: translateY(-1px);
        }
        .autofill-banner {
          background: rgba(5, 214, 134, 0.15);
          border: 1px solid rgba(5, 214, 134, 0.4);
          color: #05D686;
          border-radius: 8px;
          padding: 8px 12px;
          font-size: 0.82rem;
          font-weight: 600;
          display: flex;
          align-items: center;
          gap: 8px;
          margin-top: 4px;
        }
      </style>

      <div class="editor-container">
        <!-- Section: Identità Veicolo -->
        <div class="section-header">
          <ha-icon icon="mdi:car-key"></ha-icon>
          <span>Identità Veicolo & Tracker</span>
        </div>

        <div class="field-row">
          <label for="entity_select">Seleziona Tracker GPS *</label>
          <div style="display: flex; gap: 8px;">
            <select id="entity_select" style="flex: 1;">
              <option value="${escapeHtml(cfg.entity || '')}">${escapeHtml(cfg.entity || '-- Seleziona un veicolo --')}</option>
            </select>
            <button id="btn-autofill" class="btn-autofill" type="button" title="Rileva e precompila automaticamente">
              <ha-icon icon="mdi:auto-fix"></ha-icon>
              <span>Auto-Compila</span>
            </button>
          </div>
          <input type="text" id="entity" value="${escapeHtml(cfg.entity || '')}" style="margin-top: 4px;" placeholder="device_tracker.trackting_tracker" />
          <span class="help-text">Seleziona il tracker: ID hardware, titolo, targa e sensori vengono precompilati in automatico.</span>
        </div>

        <div id="autofill-banner" class="autofill-banner" style="display: none;">
          <ha-icon icon="mdi:check-circle"></ha-icon>
          <span id="autofill-msg">Veicolo rilevato: sensori precompilati!</span>
        </div>

        <div class="field-row">
          <label for="device_id">ID Dispositivo (Hardware ID)</label>
          <input type="text" id="device_id" value="${escapeHtml(cfg.device_id || '')}" placeholder="es. 70AA11BB22CC" />
          <span class="help-text">Codice identificativo univoco del tracker (rilevato automaticamente).</span>
        </div>

        <div class="field-row">
          <label for="title">Nome Veicolo</label>
          <input type="text" id="title" value="${escapeHtml(cfg.title || '')}" placeholder="es. La Mia Moto" />
        </div>

        <div class="field-row">
          <label for="plate">Targa</label>
          <input type="text" id="plate" value="${escapeHtml(cfg.plate || '')}" placeholder="es. AB123CD" />
        </div>

        <div class="field-row">
          <label for="plate_style">Stile Targa</label>
          <select id="plate_style">
            <option value="italian" ${cfg.plate_style !== 'minimal' ? 'selected' : ''}>Targa Italiana Ufficiale (Bande Blu UE)</option>
            <option value="minimal" ${cfg.plate_style === 'minimal' ? 'selected' : ''}>Semplice Minimalista</option>
          </select>
        </div>

        <div class="field-row">
          <label for="vehicle_type">Tipologia Veicolo</label>
          <select id="vehicle_type">
            <option value="scooter" ${cfg.vehicle_type === 'scooter' ? 'selected' : ''}>Scooter (Honda SH, Beverly, Vespa, TMAX)</option>
            <option value="moto" ${cfg.vehicle_type === 'moto' ? 'selected' : ''}>Moto (Sport, Touring, Enduro)</option>
            <option value="car" ${cfg.vehicle_type === 'car' ? 'selected' : ''}>Automobile</option>
            <option value="bike" ${cfg.vehicle_type === 'bike' ? 'selected' : ''}>Bicicletta / e-Bike</option>
            <option value="van" ${cfg.vehicle_type === 'van' ? 'selected' : ''}>Furgone / Camper</option>
          </select>
        </div>

        <!-- Section: Sensori Collegati -->
        <div class="section-header">
          <ha-icon icon="mdi:connection"></ha-icon>
          <span>Sensori Dedicati (Precompilati automaticamente)</span>
        </div>

        <div class="field-row">
          <label for="battery_sensor">Sensore Batteria Tracker</label>
          <input type="text" id="battery_sensor" list="list-battery" value="${escapeHtml(cfg.battery_sensor || '')}" placeholder="sensor.moto_batteria" />
          <datalist id="list-battery"></datalist>
        </div>

        <div class="field-row">
          <label for="alarm_sensor">Sensore Allarme Antifurto</label>
          <input type="text" id="alarm_sensor" list="list-alarm" value="${escapeHtml(cfg.alarm_sensor || '')}" placeholder="binary_sensor.moto_allarme_antifurto" />
          <datalist id="list-alarm"></datalist>
        </div>

        <div class="field-row">
          <label for="armed_sensor">Sensore Protezione Inserita</label>
          <input type="text" id="armed_sensor" list="list-armed" value="${escapeHtml(cfg.armed_sensor || '')}" placeholder="binary_sensor.moto_protezione_inserita" />
          <datalist id="list-armed"></datalist>
        </div>

        <div class="field-row">
          <label for="beacon_battery_sensor">Sensore Batteria Tag Portachiavi</label>
          <input type="text" id="beacon_battery_sensor" list="list-beacon" value="${escapeHtml(cfg.beacon_battery_sensor || '')}" placeholder="binary_sensor.moto_batteria_tag_scarica" />
          <datalist id="list-beacon"></datalist>
        </div>

        <div class="field-row">
          <label for="gsm_sensor">Sensore Segnale GSM</label>
          <input type="text" id="gsm_sensor" list="list-gsm" value="${escapeHtml(cfg.gsm_sensor || '')}" placeholder="sensor.moto_segnale_gsm" />
          <datalist id="list-gsm"></datalist>
        </div>

        <div class="field-row">
          <label for="remaining_calls_sensor">Sensore Chiamate Rimanenti</label>
          <input type="text" id="remaining_calls_sensor" list="list-calls" value="${escapeHtml(cfg.remaining_calls_sensor || '')}" placeholder="sensor.moto_chiamate_rimanenti" />
          <datalist id="list-calls"></datalist>
        </div>

        <div class="field-row">
          <label for="speed_sensor">Sensore Velocità</label>
          <input type="text" id="speed_sensor" list="list-speed" value="${escapeHtml(cfg.speed_sensor || '')}" placeholder="sensor.moto_velocita" />
          <datalist id="list-speed"></datalist>
        </div>

        <!-- Section: Personalizzazione Visualizzazione -->
        <div class="section-header">
          <ha-icon icon="mdi:tune-variant"></ha-icon>
          <span>Visibilità Moduli</span>
        </div>

        <div class="toggle-grid">
          <div class="toggle-item">
            <input type="checkbox" id="show_map" ${cfg.show_map !== false ? 'checked' : ''} />
            <label for="show_map">Mappa GPS</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_plate" ${cfg.show_plate !== false ? 'checked' : ''} />
            <label for="show_plate">Targa</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_battery" ${cfg.show_battery !== false ? 'checked' : ''} />
            <label for="show_battery">Batteria Tracker</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_beacon" ${cfg.show_beacon !== false ? 'checked' : ''} />
            <label for="show_beacon">Tag Portachiavi</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_gsm" ${cfg.show_gsm !== false ? 'checked' : ''} />
            <label for="show_gsm">Segnale GSM</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_calls" ${cfg.show_calls !== false ? 'checked' : ''} />
            <label for="show_calls">Chiamate Emergenza</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_speed" ${cfg.show_speed !== false ? 'checked' : ''} />
            <label for="show_speed">Velocità & Moto</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_last_seen" ${cfg.show_last_seen !== false ? 'checked' : ''} />
            <label for="show_last_seen">Ultimo Fix</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_device_info" ${cfg.show_device_info !== false ? 'checked' : ''} />
            <label for="show_device_info">Barra Hardware</label>
          </div>
          <div class="toggle-item">
            <input type="checkbox" id="show_actions" ${cfg.show_actions !== false ? 'checked' : ''} />
            <label for="show_actions">Pulsanti Rapidi</label>
          </div>
        </div>

        <!-- Section: Configurazione Mappa -->
        <div class="section-header">
          <ha-icon icon="mdi:map"></ha-icon>
          <span>Impostazioni Mappa</span>
        </div>

        <div class="field-row">
          <label for="map_theme">Tema Mappa</label>
          <select id="map_theme">
            <option value="dark" ${cfg.map_theme !== 'light' ? 'selected' : ''}>Dark Stealth (Ufficiale Trackting)</option>
            <option value="light" ${cfg.map_theme === 'light' ? 'selected' : ''}>Light Voyager</option>
          </select>
        </div>

        <div class="field-row">
          <label for="map_height">Altezza Mappa (px)</label>
          <input type="number" id="map_height" value="${parseInt(cfg.map_height, 10) || 230}" min="150" max="600" />
        </div>

        <div class="field-row">
          <label for="zoom">Livello Zoom (1-19)</label>
          <input type="number" id="zoom" value="${parseInt(cfg.zoom, 10) || 16}" min="1" max="19" />
        </div>

        <!-- Section: Entità Personalizzate Aggiuntive -->
        <div class="section-header">
          <ha-icon icon="mdi:playlist-plus"></ha-icon>
          <span>Entità Aggiuntive (Sensori Extra)</span>
        </div>
        <div class="field-row">
          <label for="extra_entities_text">Entità separate da virgola (es. sensor.km_moto, lock.sella)</label>
          <textarea id="extra_entities_text" rows="2" placeholder="sensor.chilometri, sensor.temperatura">${escapeHtml(this._formatExtrasForText())}</textarea>
          <span class="help-text">Puoi aggiungere qualsiasi sensore aggiuntivo di Home Assistant nella griglia.</span>
        </div>
      </div>
    `;

    // Bind entity_select
    const select = this.querySelector("#entity_select");
    if (select) {
      select.addEventListener("change", (e) => {
        const selectedId = e.target.value;
        if (selectedId) {
          const entityIn = this.querySelector("#entity");
          if (entityIn) entityIn.value = selectedId;
          this._onEntitySelected(selectedId);
        }
      });
    }

    // Bind btn-autofill
    const btnAutofill = this.querySelector("#btn-autofill");
    if (btnAutofill) {
      btnAutofill.addEventListener("click", () => {
        const ent = this.querySelector("#entity")?.value.trim() || this.querySelector("#entity_select")?.value;
        if (ent) {
          this._onEntitySelected(ent);
        }
      });
    }

    this.querySelectorAll("input, select, textarea").forEach(el => {
      el.addEventListener("change", () => this._valueChanged());
      el.addEventListener("input", () => this._valueChanged());
    });
  }

  _formatExtrasForText() {
    const extras = (this._config && this._config.extra_entities) || [];
    if (!Array.isArray(extras)) return "";
    return extras.map(e => (typeof e === "string" ? e : e.entity)).filter(Boolean).join(", ");
  }

  _valueChanged() {
    if (!this._config) return;

    const extrasRaw = this.querySelector("#extra_entities_text")?.value.trim() || "";
    const extras = extrasRaw
      ? extrasRaw.split(",").map(s => s.trim()).filter(Boolean)
      : [];

    const entityVal = (this.querySelector("#entity")?.value || this.querySelector("#entity_select")?.value || "").trim();

    const newConfig = {
      ...this._config,
      entity: entityVal,
      title: this.querySelector("#title")?.value.trim() || "",
      plate: this.querySelector("#plate")?.value.trim() || "",
      device_id: this.querySelector("#device_id")?.value.trim() || "",
      plate_style: this.querySelector("#plate_style")?.value || "italian",
      vehicle_type: this.querySelector("#vehicle_type")?.value || "scooter",
      map_theme: this.querySelector("#map_theme")?.value || "dark",
      battery_sensor: this.querySelector("#battery_sensor")?.value.trim() || "",
      alarm_sensor: this.querySelector("#alarm_sensor")?.value.trim() || "",
      armed_sensor: this.querySelector("#armed_sensor")?.value.trim() || "",
      beacon_battery_sensor: this.querySelector("#beacon_battery_sensor")?.value.trim() || "",
      gsm_sensor: this.querySelector("#gsm_sensor")?.value.trim() || "",
      remaining_calls_sensor: this.querySelector("#remaining_calls_sensor")?.value.trim() || "",
      speed_sensor: this.querySelector("#speed_sensor")?.value.trim() || "",
      show_map: this.querySelector("#show_map")?.checked !== false,
      show_plate: this.querySelector("#show_plate")?.checked !== false,
      show_battery: this.querySelector("#show_battery")?.checked !== false,
      show_beacon: this.querySelector("#show_beacon")?.checked !== false,
      show_gsm: this.querySelector("#show_gsm")?.checked !== false,
      show_calls: this.querySelector("#show_calls")?.checked !== false,
      show_speed: this.querySelector("#show_speed")?.checked !== false,
      show_last_seen: this.querySelector("#show_last_seen")?.checked !== false,
      show_device_info: this.querySelector("#show_device_info")?.checked !== false,
      show_actions: this.querySelector("#show_actions")?.checked !== false,
      map_height: parseInt(this.querySelector("#map_height")?.value, 10) || 230,
      zoom: parseInt(this.querySelector("#zoom")?.value, 10) || 16,
      extra_entities: extras,
    };

    this._config = newConfig;

    const event = new CustomEvent("config-changed", {
      detail: { config: newConfig },
      bubbles: true,
      composed: true,
    });
    this.dispatchEvent(event);
  }
}

customElements.define("trackting-card", TracktingCard);
customElements.define("trackting-card-editor", TracktingCardEditor);

console.info(
  `%c TRACKTING-CARD %c v${CARD_VERSION} `,
  "color: white; background: #00A3FF; font-weight: 700; border-radius: 4px 0 0 4px;",
  "color: white; background: #0B1322; font-weight: 700; border-radius: 0 4px 4px 0;"
);
