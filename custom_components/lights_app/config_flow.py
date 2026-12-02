"""Config flow for lights_app integration."""

import re
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.const import CONF_ADDRESS
from homeassistant.data_entry_flow import FlowResult

from .connection import (
    BLE_ERRORS,
    UnsupportedDeviceError,
    async_connect,
    async_disconnect,
)
from .const import DOMAIN, LOGGER


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered_devices: dict[str, BluetoothServiceInfoBleak] = {}

    async def async_step_bluetooth(
        self, discovery: BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle the bluetooth discovery step."""
        if not self.supported_bluetooth_name(discovery.name):
            return self.async_abort(reason="not_supported")
        await self.async_set_unique_id(discovery.address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery
        self.context["title_placeholders"] = {"name": discovery.address}
        return await self.async_step_user()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if discovery := self._discovery_info:
            self._discovered_devices[discovery.address] = discovery
        else:
            for discovery in async_discovered_service_info(self.hass):
                if self.supported_bluetooth_name(discovery.name):
                    self._discovered_devices[discovery.address] = discovery
        errors: dict[str, str] = {}

        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            discovery_info = self._discovered_devices[address]
            local_name = discovery_info.name
            await self.async_set_unique_id(
                discovery_info.address, raise_on_progress=False
            )
            self._abort_if_unique_id_configured()
            try:
                client, _, _ = await async_connect(self.hass, address)
            except UnsupportedDeviceError:
                return self.async_abort(reason="not_supported")
            except BLE_ERRORS as err:
                LOGGER.debug(
                    "%s: unable to verify Lights App controller: %s", address, err
                )
                errors["base"] = "cannot_connect"
            else:
                await async_disconnect(client)
                return self.async_create_entry(
                    title=local_name,
                    data={
                        CONF_ADDRESS: discovery_info.address,
                    },
                )

        if not self._discovered_devices:
            return self.async_abort(reason="no_devices_found")

        data_schema = vol.Schema(
            {
                vol.Required(CONF_ADDRESS): vol.In(
                    {
                        service_info.address: (
                            f"{service_info.name} ({service_info.address})"
                        )
                        for service_info in self._discovered_devices.values()
                    }
                ),
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
        )

    def supported_bluetooth_name(self, name):
        return re.match(r"^LED-\d-\d\d-00000000$", name) is not None
