"""API Client for Trackting cloud services."""
from __future__ import annotations

import asyncio
import logging
from typing import Any
import aiohttp

from .const import DEFAULT_BASE_URL
from .normalizer import TracktingDeviceNormalizer

_LOGGER = logging.getLogger(__name__)

ENDPOINT_LOGIN = "/api/token/create"
ENDPOINT_DEVICES = "/api/device/100/1/withlastevent"
ENDPOINT_DEVICES_LEGACY = "/api/device/10/1"


class TracktingApiError(Exception):
    """General Trackting API exception."""


class TracktingAuthError(TracktingApiError):
    """Authentication failed."""


class TracktingConnectionError(TracktingApiError):
    """Connection error occurred."""


class TracktingApiClient:
    """Async client communicating with Trackting backend."""

    def __init__(
        self,
        username: str,
        password: str,
        session: aiohttp.ClientSession | None = None,
        base_url: str = DEFAULT_BASE_URL,
        normalizer: TracktingDeviceNormalizer | None = None,
    ) -> None:
        """Initialize the API client."""
        self._username = username.strip()
        self._password = password
        self._base_url = base_url.rstrip("/")
        self._session = session
        self._owns_session = False
        self._token: str | None = None
        self._user_info: dict[str, Any] = {}
        self._normalizer = normalizer or TracktingDeviceNormalizer()

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create the aiohttp session."""
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                headers={
                    "User-Agent": "Trackting/3.2.0 (iOS 17.5; iPhone15,2)",
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                }
            )
            self._owns_session = True
        return self._session

    async def close(self) -> None:
        """Close active session if owned."""
        if self._owns_session and self._session and not self._session.closed:
            await self._session.close()

    def _headers(self) -> dict[str, str]:
        """Generate headers with auth token if present."""
        headers = {
            "User-Agent": "Trackting/3.2.0 (iOS 17.5; iPhone15,2)",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    async def async_login(self) -> bool:
        """Authenticate with the Trackting cloud."""
        session = await self._get_session()
        url = f"{self._base_url}{ENDPOINT_LOGIN}"
        payload = {"email": self._username, "password": self._password}

        try:
            async with session.post(
                url,
                json=payload,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as response:
                if response.status == 200:
                    data = await response.json(content_type=None)
                    self._extract_auth_data(data)
                    _LOGGER.info("Successfully authenticated with Trackting cloud")
                    return True
                elif response.status in (401, 403):
                    raise TracktingAuthError(
                        f"Authentication failed (HTTP {response.status}): verify your credentials"
                    )
                else:
                    text = await response.text()
                    raise TracktingConnectionError(
                        f"Unexpected response during login (HTTP {response.status}): {text[:200]}"
                    )
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TracktingConnectionError(f"Connection failed during Trackting login: {err}") from err

    def _extract_auth_data(self, data: Any) -> None:
        """Extract token or user info from login response."""
        if not isinstance(data, dict):
            return

        # Token lookups
        token_keys = ["token", "access_token", "jwt", "id_token", "authToken", "Token", "AccessToken"]
        for key in token_keys:
            if key in data and isinstance(data[key], str):
                self._token = data[key]
                break

        # Check nested structures (e.g. data.token or result.token)
        if not self._token:
            for nested in ["data", "result", "payload"]:
                if isinstance(data.get(nested), dict):
                    for key in token_keys:
                        if key in data[nested] and isinstance(data[nested][key], str):
                            self._token = data[nested][key]
                            break

        self._user_info = data

    async def _async_get_json(self, endpoint: str) -> tuple[int, Any, str]:
        """Execute an authenticated GET request with single 401 re-login retry."""
        session = await self._get_session()

        if not self._token:
            await self.async_login()

        url = f"{self._base_url}{endpoint}"
        try:
            async with session.get(
                url,
                headers=self._headers(),
                timeout=aiohttp.ClientTimeout(total=10),
            ) as response:
                if response.status == 401:
                    _LOGGER.debug("Token expired, attempting re-login")
                    await self.async_login()
                    async with session.get(
                        url,
                        headers=self._headers(),
                        timeout=aiohttp.ClientTimeout(total=10),
                    ) as retry_resp:
                        if retry_resp.status == 200:
                            return 200, await retry_resp.json(content_type=None), ""
                        if retry_resp.status == 401:
                            raise TracktingAuthError("Unauthorized when fetching devices")
                        return retry_resp.status, None, await retry_resp.text()

                if response.status == 200:
                    return 200, await response.json(content_type=None), ""

                return response.status, None, await response.text()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            _LOGGER.error("Error connecting to Trackting (%s): %s", url, err)
            raise TracktingConnectionError(f"Network error fetching devices: {err}") from err

    async def async_get_devices(self) -> list[dict[str, Any]]:
        """Fetch all devices with their latest event and decrypted GPS telemetry."""
        status, data, text = await self._async_get_json(ENDPOINT_DEVICES)
        if status == 200:
            return self._normalize_devices(data)

        if status == 404:
            _LOGGER.warning(
                "Endpoint %s returned 404, falling back to legacy %s",
                ENDPOINT_DEVICES,
                ENDPOINT_DEVICES_LEGACY,
            )
            status, data, text = await self._async_get_json(ENDPOINT_DEVICES_LEGACY)
            if status == 200:
                return self._normalize_devices(data)

        _LOGGER.warning("Device request failed (HTTP %s): %s", status, text[:200])
        raise TracktingApiError(f"Failed to fetch devices (HTTP {status})")

    def _normalize_devices(self, raw_data: Any) -> list[dict[str, Any]]:
        """Normalize raw device payload using the injected device normalizer."""
        return self._normalizer.normalize_devices(raw_data)
