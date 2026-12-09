"""Device tracker platform for Trackting."""
from __future__ import annotations

from typing import Any

from homeassistant.components.device_tracker import SourceType, TrackerEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    ATTR_ADDRESS,
    ATTR_DEVICE_ID,
    ATTR_HEADING,
    ATTR_IMEI,
    ATTR_IS_ALARM,
    ATTR_IS_MOVING,
    ATTR_LAST_EVENT_TYPE,
    ATTR_LAST_SEEN,
    ATTR_LAST_TELEMETRY_AT,
    ATTR_MODEL,
    ATTR_SERIAL,
    ATTR_SPEED,
    DOMAIN,
    MANUFACTURER,
)
from .coordinator import TracktingDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Trackting device tracker entities."""
    coordinator: TracktingDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities = [
        TracktingDeviceTracker(coordinator, device_id)
        for device_id in coordinator.data
    ]

    async_add_entities(entities)


class TracktingDeviceTracker(CoordinatorEntity[TracktingDataUpdateCoordinator], TrackerEntity):
    """Representation of a Trackting GPS tracker."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the device tracker."""
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"trackting_{device_id}_tracker"
        self._attr_name = "Posizione"

    @property
    def _device_data(self) -> dict[str, Any]:
        """Return the current device data from coordinator."""
        return self.coordinator.data.get(self._device_id, {})

    @property
    def source_type(self) -> SourceType:
        """Return the source type of the device."""
        return SourceType.GPS

    @property
    def latitude(self) -> float | None:
        """Return latitude value of the device."""
        return self._device_data.get("latitude")

    @property
    def longitude(self) -> float | None:
        """Return longitude value of the device."""
        return self._device_data.get("longitude")

    @property
    def location_accuracy(self) -> int:
        """Return the location accuracy of the device in meters."""
        accuracy = self._device_data.get("accuracy", 0)
        try:
            return int(float(accuracy))
        except (ValueError, TypeError):
            return 0

    @property
    def icon(self) -> str:
        """Return dynamic icon based on alarm or moving state."""
        if self._device_data.get("is_alarm"):
            return "mdi:shield-alert"
        if self._device_data.get("is_moving"):
            return "mdi:motion-sensor"
        return "mdi:crosshairs-gps"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return device extra attributes."""
        data = self._device_data
        attrs: dict[str, Any] = {
            ATTR_DEVICE_ID: self._device_id,
            "idDevice": self._device_id,
            "hardware_id": self._device_id,
            ATTR_IS_ALARM: data.get("is_alarm", False),
            ATTR_IS_MOVING: data.get("is_moving", False),
            "online": bool(data.get("online", True)),
        }
        plate = data.get("plate") or data.get("targa") or (data.get("raw", {}) if isinstance(data.get("raw"), dict) else {}).get("targa")
        if plate:
            attrs["targa"] = plate
            attrs["plate"] = plate
        if data.get("name"):
            attrs["device_name"] = data["name"]
        if "is_armed" in data:
            attrs["is_armed"] = data["is_armed"]
        if data.get("gsm_signal") is not None:
            attrs["segnale_gsm"] = data["gsm_signal"]
        if "beacon_battery_low" in data:
            attrs["batteria_tag_bassa"] = data["beacon_battery_low"]
        if data.get("remaining_calls") is not None:
            attrs["chiamate_rimanenti"] = data["remaining_calls"]
        if data.get("speed") is not None:
            attrs[ATTR_SPEED] = data["speed"]
        if data.get("heading") is not None:
            attrs[ATTR_HEADING] = data["heading"]
        if data.get("address"):
            attrs[ATTR_ADDRESS] = data["address"]
        if data.get("last_seen"):
            attrs[ATTR_LAST_SEEN] = data["last_seen"]
        if data.get("last_telemetry_at"):
            attrs[ATTR_LAST_TELEMETRY_AT] = data["last_telemetry_at"]
        if data.get("last_event_type") is not None:
            attrs[ATTR_LAST_EVENT_TYPE] = data["last_event_type"]
        if data.get("imei"):
            attrs[ATTR_IMEI] = data["imei"]
        if data.get("serial"):
            attrs[ATTR_SERIAL] = data["serial"]
        if data.get("model"):
            attrs[ATTR_MODEL] = data["model"]
        if data.get("firmware_version"):
            attrs["firmwareVersion"] = data["firmware_version"]
        if data.get("hw_version"):
            attrs["hwVersion"] = data["hw_version"]
        if data.get("sim_type"):
            attrs["schedaTipo"] = data["sim_type"]
        if data.get("subscription_expiry"):
            attrs["dataScadenzaAbbonamento"] = data["subscription_expiry"]
        if data.get("last_call"):
            attrs["dataUltimaChiamata"] = data["last_call"]
        if data.get("parking_count") is not None:
            attrs["nParcheggi"] = data["parking_count"]
        if data.get("alarms_count") is not None:
            attrs["nAllarmi"] = data["alarms_count"]
        if data.get("total_messages") is not None:
            attrs["nTotaleMessaggi"] = data["total_messages"]
        if data.get("upside_down") is not None:
            attrs["sottoSopra"] = data["upside_down"]
        return attrs

    @property
    def device_info(self) -> DeviceInfo:
        """Return device registry info for Home Assistant."""
        data = self._device_data
        return DeviceInfo(
            identifiers={(DOMAIN, self._device_id)},
            name=data.get("name", f"Trackting {self._device_id}"),
            manufacturer=MANUFACTURER,
            model=data.get("model", "Smart GPS Tracker"),
            sw_version=data.get("firmware_version") or None,
            hw_version=data.get("hw_version") or None,
            serial_number=self._device_id or None,
        )
