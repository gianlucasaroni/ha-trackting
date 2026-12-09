"""DataUpdateCoordinator for Trackting."""
from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    TracktingApiClient,
    TracktingApiError,
    TracktingAuthError,
    TracktingConnectionError,
)
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class TracktingDataUpdateCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Class to manage fetching Trackting data from the cloud."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: TracktingApiClient,
        update_interval_sec: int,
    ) -> None:
        """Initialize the coordinator."""
        self.api = api
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=update_interval_sec),
        )

    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Fetch data from Trackting API."""
        try:
            devices = await self.api.async_get_devices()
            result = {dev["device_id"]: dev for dev in devices if "device_id" in dev}
            gps_count = sum(
                1
                for dev in result.values()
                if dev.get("latitude") is not None and dev.get("longitude") is not None
            )
            _LOGGER.info(
                "Trackting sync complete: %d device(s), %d with valid GPS fix",
                len(result),
                gps_count,
            )
            return result
        except TracktingAuthError as err:
            raise ConfigEntryAuthFailed(f"Trackting authentication expired: {err}") from err
        except TracktingConnectionError as err:
            raise UpdateFailed(f"Connection error fetching Trackting data: {err}") from err
        except TracktingApiError as err:
            raise UpdateFailed(f"Trackting API error: {err}") from err
