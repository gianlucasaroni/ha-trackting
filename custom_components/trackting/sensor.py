"""Sensor platform for Trackting."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfSpeed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MANUFACTURER
from .coordinator import TracktingDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Trackting sensors."""
    coordinator: TracktingDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[SensorEntity] = []
    for device_id in coordinator.data:
        entities.append(TracktingBatterySensor(coordinator, device_id))
        entities.append(TracktingLastSeenSensor(coordinator, device_id))
        entities.append(TracktingSpeedSensor(coordinator, device_id))
        entities.append(TracktingGsmSignalSensor(coordinator, device_id))
        entities.append(TracktingRemainingCallsSensor(coordinator, device_id))

    async_add_entities(entities)


class TracktingBaseSensor(CoordinatorEntity[TracktingDataUpdateCoordinator], SensorEntity):
    """Base sensor for Trackting entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the base sensor."""
        super().__init__(coordinator)
        self._device_id = device_id

    @property
    def _device_data(self) -> dict[str, Any]:
        """Return the device data from coordinator."""
        return self.coordinator.data.get(self._device_id, {})

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info."""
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

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return sensor extra attributes."""
        attrs: dict[str, Any] = {
            "device_id": self._device_id,
            "idDevice": self._device_id,
        }
        plate = self._device_data.get("plate") or self._device_data.get("targa")
        if plate:
            attrs["targa"] = plate
            attrs["plate"] = plate
        return attrs


class TracktingBatterySensor(TracktingBaseSensor):
    """Battery level sensor for Trackting tracker."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the battery sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_battery"
        self._attr_name = "Batteria"

    @property
    def native_value(self) -> int | None:
        """Return the battery percentage."""
        return self._device_data.get("battery")


class TracktingLastSeenSensor(TracktingBaseSensor):
    """Last seen timestamp sensor for Trackting tracker."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the last seen sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_last_seen"
        self._attr_name = "Ultimo rilevamento"

    @property
    def native_value(self) -> datetime | None:
        """Return the last seen datetime."""
        raw_val = self._device_data.get("last_seen")
        if not raw_val:
            return None

        if isinstance(raw_val, (int, float)):
            # Timestamp in milliseconds or seconds
            if raw_val > 1e11:
                raw_val = raw_val / 1000.0
            return dt_util.utc_from_timestamp(raw_val)

        if isinstance(raw_val, str):
            try:
                parsed = dt_util.parse_datetime(raw_val)
                if parsed is not None:
                    if parsed.tzinfo is None:
                        parsed = parsed.replace(tzinfo=timezone.utc)
                    return dt_util.as_utc(parsed)
            except Exception:
                pass
        return None


class TracktingSpeedSensor(TracktingBaseSensor):
    """Vehicle speed sensor for Trackting."""

    _attr_device_class = SensorDeviceClass.SPEED
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfSpeed.KILOMETERS_PER_HOUR

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the speed sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_speed"
        self._attr_name = "Velocità"

    @property
    def native_value(self) -> float | None:
        """Return the current vehicle speed."""
        val = self._device_data.get("speed")
        if val is not None:
            try:
                return round(float(val), 1)
            except (ValueError, TypeError):
                return None
        return 0.0 if not self._device_data.get("is_moving") else None


class TracktingGsmSignalSensor(TracktingBaseSensor):
    """GSM signal sensor for Trackting."""

    _attr_icon = "mdi:signal-cellular-3"

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the GSM signal sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_gsm_signal"
        self._attr_name = "Segnale GSM"

    @property
    def native_value(self) -> int | None:
        """Return the GSM signal level."""
        return self._device_data.get("gsm_signal")


class TracktingRemainingCallsSensor(TracktingBaseSensor):
    """Remaining emergency phone calls sensor."""

    _attr_icon = "mdi:phone-alert"

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize remaining calls sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_remaining_calls"
        self._attr_name = "Chiamate antifurto rimanenti"

    @property
    def native_value(self) -> int | None:
        """Return remaining calls count."""
        return self._device_data.get("remaining_calls")
