"""Config flow for Trackting integration."""
from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    TracktingApiClient,
    TracktingAuthError,
    TracktingConnectionError,
)
from .const import (
    CONF_BASE_URL,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_BASE_URL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD)
)


class TracktingConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Trackting."""

    VERSION = 1

    async def _async_validate_credentials(
        self,
        username: str,
        password: str,
        base_url: str,
    ) -> str | None:
        """Validate Trackting credentials and return an error key on failure."""
        session = async_get_clientsession(self.hass)
        client = TracktingApiClient(
            username=username,
            password=password,
            session=session,
            base_url=base_url,
        )

        try:
            await client.async_login()
        except TracktingAuthError:
            return "invalid_auth"
        except TracktingConnectionError:
            return "cannot_connect"
        except Exception as ex:  # pylint: disable=broad-except
            _LOGGER.exception("Unexpected exception in config flow: %s", ex)
            return "unknown"
        return None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            username = user_input[CONF_USERNAME].strip()
            password = user_input[CONF_PASSWORD]
            base_url = user_input.get(CONF_BASE_URL, DEFAULT_BASE_URL).strip()
            scan_interval = user_input.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)

            await self.async_set_unique_id(username.lower())
            self._abort_if_unique_id_configured()

            error = await self._async_validate_credentials(
                username=username,
                password=password,
                base_url=base_url,
            )
            if error is None:
                return self.async_create_entry(
                    title=f"Trackting ({username})",
                    data={
                        CONF_USERNAME: username,
                        CONF_PASSWORD: password,
                        CONF_BASE_URL: base_url,
                        CONF_SCAN_INTERVAL: scan_interval,
                    },
                )
            errors["base"] = error

        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME): str,
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
                vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Clamp(min=MIN_SCAN_INTERVAL)
                ),
                vol.Optional(CONF_BASE_URL, default=DEFAULT_BASE_URL): str,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> FlowResult:
        """Perform reauth upon an API authentication error."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Confirm reauth dialog and update the stored password."""
        errors: dict[str, str] = {}
        reauth_entry = self._get_reauth_entry()
        username = reauth_entry.data[CONF_USERNAME]
        base_url = reauth_entry.options.get(
            CONF_BASE_URL,
            reauth_entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
        )

        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            error = await self._async_validate_credentials(
                username=username,
                password=password,
                base_url=base_url,
            )
            if error is None:
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_PASSWORD: password},
                )
            errors["base"] = error

        schema = vol.Schema(
            {
                vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
            }
        )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            description_placeholders={CONF_USERNAME: username},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> TracktingOptionsFlowHandler:
        """Get the options flow handler."""
        return TracktingOptionsFlowHandler()


class TracktingOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle Trackting options flow."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Manage Trackting options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )
        current_base_url = self.config_entry.options.get(
            CONF_BASE_URL,
            self.config_entry.data.get(CONF_BASE_URL, DEFAULT_BASE_URL),
        )

        schema = vol.Schema(
            {
                vol.Optional(CONF_SCAN_INTERVAL, default=current_interval): vol.All(
                    vol.Coerce(int), vol.Clamp(min=MIN_SCAN_INTERVAL)
                ),
                vol.Optional(CONF_BASE_URL, default=current_base_url): str,
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)
