"""Binary sensor platform for Trackting."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import TracktingDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Trackting binary sensors."""
    coordinator: TracktingDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    entities: list[BinarySensorEntity] = []
    for device_id in coordinator.data:
        entities.append(TracktingAlarmBinarySensor(coordinator, device_id))
        entities.append(TracktingArmedBinarySensor(coordinator, device_id))
        entities.append(TracktingMovingBinarySensor(coordinator, device_id))
        entities.append(TracktingConnectivityBinarySensor(coordinator, device_id))
        entities.append(TracktingBeaconBatteryBinarySensor(coordinator, device_id))

    async_add_entities(entities)


class TracktingBaseBinarySensor(CoordinatorEntity[TracktingDataUpdateCoordinator], BinarySensorEntity):
    """Base binary sensor for Trackting."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the base binary sensor."""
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
        """Return binary sensor extra attributes."""
        attrs: dict[str, Any] = {
            "device_id": self._device_id,
            "idDevice": self._device_id,
        }
        plate = self._device_data.get("plate") or self._device_data.get("targa")
        if plate:
            attrs["targa"] = plate
            attrs["plate"] = plate
        return attrs


class TracktingAlarmBinarySensor(TracktingBaseBinarySensor):
    """Binary sensor for alarm / theft state."""

    _attr_device_class = BinarySensorDeviceClass.SAFETY

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the alarm sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_alarm"
        self._attr_name = "Allarme antifurto"

    @property
    def is_on(self) -> bool:
        """Return True if alarm is triggered."""
        return bool(self._device_data.get("is_alarm", False))

    @property
    def icon(self) -> str:
        """Return icon depending on state."""
        return "mdi:shield-alert" if self.is_on else "mdi:shield-check"


class TracktingMovingBinarySensor(TracktingBaseBinarySensor):
    """Binary sensor for moving state."""

    _attr_device_class = BinarySensorDeviceClass.MOVING

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize the moving sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_moving"
        self._attr_name = "In movimento"

    @property
    def is_on(self) -> bool:
        """Return True if vehicle is currently moving."""
        return bool(self._device_data.get("is_moving", False))


class TracktingConnectivityBinarySensor(TracktingBaseBinarySensor):
    """Binary sensor for cloud connectivity."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize connectivity sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_connectivity"
        self._attr_name = "Connessione Cloud"

    @property
    def is_on(self) -> bool:
        """Return True if tracker is online."""
        return bool(self._device_data.get("online", True))


class TracktingArmedBinarySensor(TracktingBaseBinarySensor):
    """Binary sensor for armed protection state."""

    _attr_icon = "mdi:shield-lock"

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize armed sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_armed"
        self._attr_name = "Protezione inserita"

    @property
    def is_on(self) -> bool:
        """Return True if anti-theft is armed."""
        return bool(self._device_data.get("is_armed", True))

    @property
    def icon(self) -> str:
        """Return dynamic shield icon."""
        return "mdi:shield-lock" if self.is_on else "mdi:shield-lock-open-outline"


class TracktingBeaconBatteryBinarySensor(TracktingBaseBinarySensor):
    """Binary sensor for wireless beacon keyfob battery."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY

    def __init__(
        self,
        coordinator: TracktingDataUpdateCoordinator,
        device_id: str,
    ) -> None:
        """Initialize beacon battery sensor."""
        super().__init__(coordinator, device_id)
        self._attr_unique_id = f"trackting_{device_id}_beacon_battery"
        self._attr_name = "Batteria Tag Portachiavi scarica"

    @property
    def is_on(self) -> bool:
        """Return True if beacon battery is low."""
        return bool(self._device_data.get("beacon_battery_low", False))

