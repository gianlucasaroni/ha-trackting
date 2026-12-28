"""Unit tests for Trackting config flow (password selector and reauth flow)."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

_COMPONENT_DIR = (
    Path(__file__).resolve().parent.parent / "custom_components" / "trackting"
)


def _install_ha_stubs() -> None:
    """Install minimal Home Assistant stubs so config_flow imports cleanly without HA."""
    ha = types.ModuleType("homeassistant")
    ha.__path__ = []
    sys.modules["homeassistant"] = ha

    ha_const = types.ModuleType("homeassistant.const")

    class Platform:
        DEVICE_TRACKER = "device_tracker"
        SENSOR = "sensor"
        BINARY_SENSOR = "binary_sensor"

    ha_const.Platform = Platform
    sys.modules["homeassistant.const"] = ha_const

    ha_core = types.ModuleType("homeassistant.core")
    ha_core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = ha_core

    ha_flow = types.ModuleType("homeassistant.data_entry_flow")
    ha_flow.FlowResult = dict
    sys.modules["homeassistant.data_entry_flow"] = ha_flow

    ha_ce = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        def __init__(self, data: dict, options: dict | None = None, entry_id: str = "entry_1"):
            self.data = data
            self.options = options or {}
            self.entry_id = entry_id

    class ConfigFlow:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__()

        def __init__(self) -> None:
            self.hass = MagicMock()
            self._reauth_entry: ConfigEntry | None = None

        def _get_reauth_entry(self) -> ConfigEntry:
            assert self._reauth_entry is not None
            return self._reauth_entry

        def async_show_form(
            self,
            *,
            step_id: str,
            data_schema=None,
            errors=None,
            description_placeholders=None,
        ) -> dict:
            return {
                "type": "form",
                "step_id": step_id,
                "data_schema": data_schema,
                "errors": errors or {},
                "description_placeholders": description_placeholders,
            }

        def async_create_entry(self, *, title: str, data: dict) -> dict:
            return {"type": "create_entry", "title": title, "data": data}

        def async_update_reload_and_abort(
            self,
            entry: ConfigEntry,
            *,
            data_updates: dict | None = None,
            reason: str = "reauth_successful",
        ) -> dict:
            return {
                "type": "abort",
                "reason": reason,
                "entry": entry,
                "data_updates": data_updates,
            }

        async def async_set_unique_id(self, unique_id: str) -> None:
            self._unique_id = unique_id

        def _abort_if_unique_id_configured(self) -> None:
            return None

    class OptionsFlow:
        def __init__(self) -> None:
            self.config_entry = None

    ha_ce.ConfigEntry = ConfigEntry
    ha_ce.ConfigFlow = ConfigFlow
    ha_ce.OptionsFlow = OptionsFlow
    sys.modules["homeassistant.config_entries"] = ha_ce

    ha_helpers = types.ModuleType("homeassistant.helpers")
    ha_helpers.__path__ = []
    sys.modules["homeassistant.helpers"] = ha_helpers

    ha_aiohttp = types.ModuleType("homeassistant.helpers.aiohttp_client")
    ha_aiohttp.async_get_clientsession = MagicMock(return_value=MagicMock())
    sys.modules["homeassistant.helpers.aiohttp_client"] = ha_aiohttp

    ha_selector = types.ModuleType("homeassistant.helpers.selector")

    class TextSelectorType:
        PASSWORD = "password"
        TEXT = "text"

    class TextSelectorConfig(dict):
        def __init__(self, **kwargs):
            super().__init__(**kwargs)

    class TextSelector:
        def __init__(self, config: TextSelectorConfig):
            self.config = config

        def __call__(self, value):
            return str(value)

    ha_selector.TextSelector = TextSelector
    ha_selector.TextSelectorConfig = TextSelectorConfig
    ha_selector.TextSelectorType = TextSelectorType
    sys.modules["homeassistant.helpers.selector"] = ha_selector


def _load_config_flow():
    _install_ha_stubs()

    pkg = types.ModuleType("custom_components")
    pkg.__path__ = [str(_COMPONENT_DIR.parent)]
    sys.modules["custom_components"] = pkg

    subpkg = types.ModuleType("custom_components.trackting")
    subpkg.__path__ = [str(_COMPONENT_DIR)]
    sys.modules["custom_components.trackting"] = subpkg

    for name in ("const", "gps_crypto", "normalizer", "api", "config_flow"):
        full_name = f"custom_components.trackting.{name}"
        spec = importlib.util.spec_from_file_location(
            full_name, _COMPONENT_DIR / f"{name}.py"
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        sys.modules[full_name] = mod
        spec.loader.exec_module(mod)

    return (
        sys.modules["custom_components.trackting.config_flow"],
        sys.modules["custom_components.trackting.api"],
        sys.modules["homeassistant.config_entries"].ConfigEntry,
        sys.modules["homeassistant.helpers.selector"],
    )


config_flow_mod, api_mod, StubConfigEntry, selector_mod = _load_config_flow()


class TestTracktingConfigFlow(unittest.IsolatedAsyncioTestCase):
    """Tests for password selector and reauth flow."""

    async def test_user_step_uses_password_selector(self) -> None:
        flow = config_flow_mod.TracktingConfigFlow()
        result = await flow.async_step_user()

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "user")
        schema = result["data_schema"].schema
        password_validator = next(
            val for key, val in schema.items() if getattr(key, "schema", key) == "password"
        )
        self.assertIsInstance(password_validator, selector_mod.TextSelector)
        self.assertEqual(
            password_validator.config["type"],
            selector_mod.TextSelectorType.PASSWORD,
        )

    async def test_reauth_prompts_with_password_selector(self) -> None:
        flow = config_flow_mod.TracktingConfigFlow()
        flow._reauth_entry = StubConfigEntry(
            data={
                "username": "user@example.com",
                "password": "old-password",
                "base_url": "https://saapp.azurewebsites.net",
            }
        )

        result = await flow.async_step_reauth(flow._reauth_entry.data)

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "reauth_confirm")
        self.assertEqual(
            result["description_placeholders"], {"username": "user@example.com"}
        )
        schema = result["data_schema"].schema
        password_validator = next(
            val for key, val in schema.items() if getattr(key, "schema", key) == "password"
        )
        self.assertIsInstance(password_validator, selector_mod.TextSelector)
        self.assertEqual(
            password_validator.config["type"],
            selector_mod.TextSelectorType.PASSWORD,
        )

    async def test_reauth_confirm_success_updates_and_reloads(self) -> None:
        flow = config_flow_mod.TracktingConfigFlow()
        entry = StubConfigEntry(
            data={
                "username": "user@example.com",
                "password": "old-password",
                "base_url": "https://saapp.azurewebsites.net",
            }
        )
        flow._reauth_entry = entry

        with patch.object(
            api_mod.TracktingApiClient,
            "async_login",
            new=AsyncMock(return_value="jwt-token"),
        ):
            result = await flow.async_step_reauth_confirm({"password": "new-password"})

        self.assertEqual(result["type"], "abort")
        self.assertEqual(result["reason"], "reauth_successful")
        self.assertIs(result["entry"], entry)
        self.assertEqual(result["data_updates"], {"password": "new-password"})

    async def test_reauth_confirm_invalid_auth_shows_error(self) -> None:
        flow = config_flow_mod.TracktingConfigFlow()
        flow._reauth_entry = StubConfigEntry(
            data={"username": "user@example.com", "password": "old-password"}
        )

        with patch.object(
            api_mod.TracktingApiClient,
            "async_login",
            new=AsyncMock(side_effect=api_mod.TracktingAuthError("bad creds")),
        ):
            result = await flow.async_step_reauth_confirm({"password": "wrong"})

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "reauth_confirm")
        self.assertEqual(result["errors"], {"base": "invalid_auth"})

    async def test_reauth_confirm_connection_error_shows_error(self) -> None:
        flow = config_flow_mod.TracktingConfigFlow()
        flow._reauth_entry = StubConfigEntry(
            data={"username": "user@example.com", "password": "old-password"}
        )

        with patch.object(
            api_mod.TracktingApiClient,
            "async_login",
            new=AsyncMock(side_effect=api_mod.TracktingConnectionError("timeout")),
        ):
            result = await flow.async_step_reauth_confirm({"password": "new-password"})

        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "reauth_confirm")
        self.assertEqual(result["errors"], {"base": "cannot_connect"})


if __name__ == "__main__":
    unittest.main()
