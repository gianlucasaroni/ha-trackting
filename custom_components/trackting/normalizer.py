"""Payload normalization for Trackting cloud API responses."""
from __future__ import annotations

from typing import Any

from .gps_crypto import (
    GpsDecryptor,
    GpsPosition,
    INVALID_GPS_SENTINEL,
    TracktingGpsDecryptor,
    is_valid_gps_coordinates,
)


SENSITIVE_DEVICE_KEYS = frozenset({"chiaveGps", "chiaveBle"})
MOVING_SPEED_THRESHOLD_KMH = 3.0
LOCKED_STATE_VALUE = 1


def _redact_device_secrets(payload: dict[str, Any]) -> dict[str, Any]:
    """Return a shallow-sanitized copy removing per-device cryptographic keys."""
    sanitized = {k: v for k, v in payload.items() if k not in SENSITIVE_DEVICE_KEYS}
    if isinstance(sanitized.get("device"), dict):
        sanitized["device"] = {
            k: v for k, v in sanitized["device"].items() if k not in SENSITIVE_DEVICE_KEYS
        }
    return sanitized


def _to_optional_int(value: Any) -> int | None:
    """Convert value to int if possible, otherwise return None."""
    if value is None:
        return None
    try:
        return int(float(value))
    except (ValueError, TypeError):
        return None


def _to_optional_float(value: Any) -> float | None:
    """Convert value to float if possible, otherwise return None."""
    if value is None:
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def _normalize_utc_timestamp(value: Any) -> str | None:
    """Normalize Trackting naive UTC timestamps by appending 'Z' when missing."""
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z") or "+" in cleaned[10:] or "-" in cleaned[10:]:
        return cleaned
    return f"{cleaned}Z"


class TracktingDeviceNormalizer:
    """Normalizes raw Trackting device responses into Home Assistant dicts."""

    def __init__(self, decryptor: GpsDecryptor | None = None) -> None:
        """Initialize normalizer with an injected GPS decryptor."""
        self._decryptor: GpsDecryptor = decryptor or TracktingGpsDecryptor()

    def normalize_devices(self, raw_data: Any) -> list[dict[str, Any]]:
        """Normalize raw API payload into a list of device dictionaries.

        Supports both `/api/device/100/1/withlastevent` envelope items
        (`{"device": ..., "lastevent": ..., "telemetries": [...]}`) and
        legacy flat device dictionaries from `/api/device/10/1`.
        """
        items = self._extract_item_list(raw_data)
        normalized: list[dict[str, Any]] = []

        for item in items:
            if not isinstance(item, dict):
                continue
            record = self._normalize_single_item(item)
            if record is not None:
                normalized.append(record)

        return normalized

    @staticmethod
    def _extract_item_list(raw_data: Any) -> list[Any]:
        """Unwrap list or paginated container payloads into a flat list."""
        if isinstance(raw_data, list):
            return raw_data
        if isinstance(raw_data, dict):
            for key in ("devices", "items", "data", "result"):
                if isinstance(raw_data.get(key), list):
                    return raw_data[key]
            return [raw_data]
        return []

    def _normalize_single_item(self, item: dict[str, Any]) -> dict[str, Any] | None:
        """Normalize either a withlastevent envelope or a flat device dict."""
        if isinstance(item.get("device"), dict):
            dev = item["device"]
            last_event = item.get("lastevent") if isinstance(item.get("lastevent"), dict) else None
            telemetries = item.get("telemetries") if isinstance(item.get("telemetries"), list) else []
        else:
            dev = item
            last_event = item.get("lastevent") if isinstance(item.get("lastevent"), dict) else None
            telemetries = item.get("telemetries") if isinstance(item.get("telemetries"), list) else []

        device_id = str(dev.get("idDevice", "")).strip()
        if not device_id:
            return None

        gps_key = dev.get("chiaveGps")
        position = self._resolve_position(dev, telemetries, gps_key)

        name = dev.get("friendlyName") or f"Trackting {device_id}"
        plate = str(dev.get("targa") or "").strip()
        model = str(dev.get("deviceTipo") or "SAV3").strip()
        firmware_version = str(dev.get("firmwareVersion") or "").strip()
        hw_version = str(dev.get("hwVersion") or "").strip()

        location = dev.get("location") or dev.get("position") or {}
        if not isinstance(location, dict):
            location = {}

        accuracy = _to_optional_float(
            dev.get("accuracy") or location.get("accuracy") or 0
        )
        resolved_speed = (
            position.speed
            if position and position.speed is not None
            else _to_optional_float(dev.get("speed") or location.get("speed"))
        )
        raw_is_moving = dev.get("is_moving")
        is_moving = (
            bool(raw_is_moving)
            if raw_is_moving is not None
            else (resolved_speed is not None and resolved_speed >= MOVING_SPEED_THRESHOLD_KMH)
        )
        raw_is_armed = dev.get("isArmed")
        lock_state = dev.get("lucchetto")
        is_armed = (
            bool(raw_is_armed)
            if raw_is_armed is not None
            else (lock_state == LOCKED_STATE_VALUE)
        )

        return {
            "device_id": device_id,
            "name": name,
            "plate": plate,
            "model": model,
            "device_tipo": model,
            "firmware_version": firmware_version,
            "hw_version": hw_version,
            "latitude": position.latitude if position else None,
            "longitude": position.longitude if position else None,
            "accuracy": accuracy if accuracy is not None else 0.0,
            "battery": _to_optional_int(dev.get("batteriaLevel")),
            "battery_status": dev.get("batteriaStatus"),
            "beacon_battery_low": bool(dev.get("batteriaBeaconLow", False)),
            "gsm_signal": _to_optional_int(dev.get("segnaleGsm")),
            "gsm_operator": dev.get("operatoreGsm"),
            "remaining_calls": _to_optional_int(dev.get("nChiamateRimanenti")),
            "is_alarm": bool(dev.get("isAllarme", False)),
            "is_armed": is_armed,
            "is_moving": is_moving,
            "speed": resolved_speed,
            "heading": (
                position.heading
                if position and position.heading is not None
                else _to_optional_float(dev.get("heading") or location.get("heading"))
            ),
            "address": dev.get("address") or location.get("address") or "",
            "last_seen": _normalize_utc_timestamp(dev.get("dataUltimoMessaggio")),
            "last_telemetry_at": position.timestamp if position else None,
            "last_event_type": last_event.get("tipoMessaggio") if last_event else None,
            "last_alarm_id": last_event.get("idAllarme") if last_event else None,
            "last_call": _normalize_utc_timestamp(dev.get("dataUltimaChiamata")),
            "last_pairing": _normalize_utc_timestamp(
                dev.get("dataUltimoPairing") or dev.get("dataPrimoPairing")
            ),
            "provisioning_date": _normalize_utc_timestamp(dev.get("dataProvisioning")),
            "subscription_expiry": _normalize_utc_timestamp(
                dev.get("dataScadenzaAbbonamento")
            ),
            "subscription_type": dev.get("tipoAbbonamento"),
            "sim_type": dev.get("schedaTipo"),
            "device_status": dev.get("statoDevice"),
            "parking_count": dev.get("nParcheggi"),
            "alarms_count": dev.get("nAllarmi"),
            "total_messages": dev.get("nTotaleMessaggi"),
            "upside_down": bool(dev.get("sottoSopra", False)),
            "parking_notifications": bool(dev.get("isNotificheParkingOn", False)),
            "is_encrypted": bool(dev.get("isDatiCriptati", False)),
            "lock_state": lock_state,
            "sku": dev.get("sku"),
            "user_id": dev.get("idUtente"),
            "model_type": dev.get("modelloTipo"),
            "online": bool(dev.get("isAttivo", True)),
            "raw": _redact_device_secrets(item),
        }

    def _resolve_position(
        self,
        dev: dict[str, Any],
        telemetries: list[Any],
        gps_key: Any,
    ) -> GpsPosition | None:
        """Resolve the latest valid GPS position from telemetries or legacy fields."""
        for telemetry in telemetries:
            if not isinstance(telemetry, dict):
                continue
            position = self._parse_telemetry(telemetry, gps_key)
            if position is not None:
                return position

        # Fallback for legacy/flat payloads containing direct coordinate fields
        location = dev.get("location") or dev.get("position") or {}
        if not isinstance(location, dict):
            location = {}

        lat = _to_optional_float(
            dev.get("latitude")
            if dev.get("latitude") is not None
            else dev.get("lat")
            if dev.get("lat") is not None
            else location.get("latitude")
        )
        lon = _to_optional_float(
            dev.get("longitude")
            if dev.get("longitude") is not None
            else dev.get("lon")
            if dev.get("lon") is not None
            else location.get("longitude")
        )
        if not is_valid_gps_coordinates(lat, lon):
            return None

        return GpsPosition(
            latitude=lat,  # type: ignore[arg-type]
            longitude=lon,  # type: ignore[arg-type]
            heading=_to_optional_float(dev.get("heading") or location.get("heading")),
            speed=_to_optional_float(dev.get("speed") or location.get("speed")),
        )

    def _parse_telemetry(
        self,
        telemetry: dict[str, Any],
        gps_key: Any,
    ) -> GpsPosition | None:
        """Parse a single Telemetry record, decrypting datiCriptati when required."""
        timestamp = _normalize_utc_timestamp(telemetry.get("dataTelemetria"))
        raw_lat = _to_optional_float(telemetry.get("latitudine"))
        raw_lon = _to_optional_float(telemetry.get("longitudine"))
        encrypted_data = telemetry.get("datiCriptati")

        needs_decryption = (
            isinstance(encrypted_data, str)
            and bool(encrypted_data.strip())
            and (
                raw_lat is None
                or raw_lon is None
                or raw_lat == INVALID_GPS_SENTINEL
                or raw_lon == INVALID_GPS_SENTINEL
                or not is_valid_gps_coordinates(raw_lat, raw_lon)
            )
        )

        if needs_decryption:
            if not isinstance(gps_key, str) or not gps_key:
                return None
            return self._decryptor.decrypt_telemetry(
                encrypted_data,
                gps_key,
                timestamp=timestamp,
            )

        if not is_valid_gps_coordinates(raw_lat, raw_lon):
            return None

        return GpsPosition(
            latitude=raw_lat,  # type: ignore[arg-type]
            longitude=raw_lon,  # type: ignore[arg-type]
            heading=_to_optional_float(telemetry.get("direzione")),
            speed=_to_optional_float(telemetry.get("velocita")),
            timestamp=timestamp,
        )
