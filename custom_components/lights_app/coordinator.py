"""Track one controller and recover its Bluetooth connection in place."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import timedelta

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .connection import BLE_ERRORS, GATT_TIMEOUT, async_connect, async_disconnect
from .const import LOGGER
from .utils import (
    getBrightnessCommand,
    getLightStateCommand,
    getModeCommand,
    getModeStateCommand,
    getPowerCommand,
    transformModeFromHex,
)

POLL_INTERVAL = timedelta(minutes=5)
RETRY_INTERVAL = timedelta(seconds=30)


@dataclass(frozen=True)
class LightState:
    """State reported by the light or set by a successful command."""

    power: int = 0
    brightness: int = 10
    modes: int = 0

    @property
    def is_on(self) -> bool:
        return bool(self.power & 1)


class LightsAppCoordinator(DataUpdateCoordinator[LightState | None]):
    """Serialize controller operations and reconnect without unloading entities."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.address = entry.data[CONF_ADDRESS]
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"Lights App {self.address}",
            update_interval=POLL_INTERVAL,
            always_update=False,
        )
        self._entry = entry
        self._lock = asyncio.Lock()
        self._client: BleakClientWithServiceCache | None = None
        self._write_char: BleakGATTCharacteristic | None = None
        self._reports: asyncio.Event | None = None
        self._received_power = False
        self._received_settings = False
        self._state = LightState()
        self._initialized = False
        self._closed = False

    async def _async_update_data(self) -> LightState:
        async with self._lock:
            try:
                await self._run(self._query)
            except BLE_ERRORS as err:
                self.update_interval = RETRY_INTERVAL
                raise UpdateFailed(str(err) or type(err).__name__) from err
            self.update_interval = POLL_INTERVAL
            return self._state

    async def async_set_power(self, is_on: bool, brightness: int | None = None) -> None:
        """Set power and optional brightness, preserving the timer setting."""

        async def operation() -> None:
            if brightness is not None:
                await self._write(getBrightnessCommand(brightness))
                self._state = replace(self._state, brightness=brightness)
            power = (self._state.power & 2) | int(is_on)
            await self._write(getPowerCommand(power))
            self._state = replace(self._state, power=power)

        await self._command(operation)

    async def async_set_mode(self, mode: str, enabled: bool) -> None:
        """Change one mode using the settings read from this connection."""

        async def operation() -> None:
            modes = transformModeFromHex(self._state.modes)
            modes[mode] = enabled
            command = getModeCommand(modes)
            await self._write(command)
            self._state = replace(self._state, modes=command[-1])

        await self._command(operation)

    async def _command(self, operation: Callable[[], Awaitable[None]]) -> None:
        async def apply() -> None:
            if not self._initialized:
                await self._query()
            await operation()

        async with self._lock:
            try:
                await self._run(apply)
            except BLE_ERRORS as err:
                self.update_interval = RETRY_INTERVAL
                self.async_set_update_error(err)
                self._request_refresh()
                raise HomeAssistantError(
                    f"Could not control Lights App {self.address}: {err}"
                ) from err
            self.update_interval = POLL_INTERVAL
            self.async_set_updated_data(self._state)

    async def _run(self, operation: Callable[[], Awaitable[None]]) -> None:
        """Retry a failed GATT operation once with a fresh connection."""
        for attempt in range(2):
            await self._ensure_connected()
            try:
                await operation()
                return
            except BLE_ERRORS as err:
                await self._disconnect()
                if attempt:
                    raise
                LOGGER.debug(
                    "%s: retrying after Bluetooth error: %r", self.address, err
                )
            except asyncio.CancelledError:
                await self._disconnect()
                raise

    async def _ensure_connected(self) -> None:
        if self._closed:
            raise BleakError("The Lights App connection is closed")
        if self._client is not None and self._client.is_connected:
            return
        await self._disconnect()
        client, write, notify = await async_connect(
            self.hass, self.address, self._on_disconnect
        )
        try:
            async with asyncio.timeout(GATT_TIMEOUT):
                await client.start_notify(
                    notify, lambda char, data: self._on_notify(client, data)
                )
            if self._closed or not client.is_connected:
                raise BleakError("The connection closed while starting notifications")
        except BaseException:
            await async_disconnect(client)
            raise
        self._client = client
        self._write_char = write

    async def _query(self) -> None:
        """Require both controller replies before reporting a successful refresh."""
        reports = self._reports = asyncio.Event()
        self._received_power = self._received_settings = False
        try:
            async with asyncio.timeout(GATT_TIMEOUT):
                await self._write(getLightStateCommand())
                await self._write(getModeStateCommand())
                await reports.wait()
            if self._client is None:
                raise BleakError("Disconnected while reading state")
            self._initialized = True
        except TimeoutError as err:
            raise BleakError("Timed out waiting for the controller's state") from err
        finally:
            self._reports = None

    async def _write(self, command: bytes) -> None:
        client, characteristic = self._client, self._write_char
        if client is None or characteristic is None or not client.is_connected:
            raise BleakError("Disconnected before writing command")
        async with asyncio.timeout(GATT_TIMEOUT):
            await client.write_gatt_char(characteristic, command, response=True)

    @callback
    def _on_notify(self, client: BleakClientWithServiceCache, data: bytearray) -> None:
        if client is not self._client or self._closed:
            return
        if len(data) == 5:
            self._state = replace(self._state, power=data[3])
            self._received_power = True
        elif len(data) == 18:
            self._state = replace(self._state, brightness=data[3], modes=data[-1])
            self._received_settings = True
        else:
            return

        if self._reports is not None:
            if self._received_power and self._received_settings:
                self._reports.set()
        elif self._initialized and not self._lock.locked():
            self.async_set_updated_data(self._state)

    @callback
    def _on_disconnect(self, client: BleakClientWithServiceCache) -> None:
        if client is not self._client:
            return
        self._client = None
        self._write_char = None
        self._initialized = False
        if self._reports is not None:
            self._reports.set()
        if not self._lock.locked():
            self._request_refresh()

    @callback
    def _request_refresh(self) -> None:
        if not self._closed and not self.hass.is_stopping:
            self._entry.async_create_background_task(
                self.hass,
                self.async_request_refresh(),
                f"Reconnect Lights App {self.address}",
            )

    async def _disconnect(self) -> None:
        client, self._client = self._client, None
        self._write_char = None
        self._initialized = False
        if client is not None:
            await async_disconnect(client)

    async def async_close(self) -> None:
        """Stop reconnecting and release the current connection on unload."""
        self._closed = True
        async with self._lock:
            await self._disconnect()
