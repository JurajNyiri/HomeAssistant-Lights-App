"""Open a Bluetooth connection through Home Assistant's adapters."""

import asyncio
from collections.abc import Callable

from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from .const import LOGGER, NOTIFY_CHARACTERISTIC, SERVICE, WRITE_CHARACTERISTIC

BLE_ERRORS = (BleakError, OSError, EOFError)
CONNECT_TIMEOUT = 45
GATT_TIMEOUT = 10


class UnsupportedDeviceError(BleakError):
    """The controller is missing its expected Bluetooth service or characteristics."""


async def async_connect(
    hass: HomeAssistant,
    address: str,
    on_disconnect: Callable[[BleakClientWithServiceCache], None] | None = None,
) -> tuple[
    BleakClientWithServiceCache, BleakGATTCharacteristic, BleakGATTCharacteristic
]:
    """Connect with retries using Home Assistant's current Bluetooth route."""
    device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if device is None:
        raise BleakError(f"{address} is not visible to a connectable Bluetooth adapter")

    try:
        async with asyncio.timeout(CONNECT_TIMEOUT):
            client = await establish_connection(
                BleakClientWithServiceCache,
                device,
                name=address,
                disconnected_callback=on_disconnect,
                use_services_cache=True,
                max_attempts=3,
            )
    except TimeoutError as err:
        raise BleakError(f"Timed out connecting to {address}") from err
    try:
        service = client.services.get_service(SERVICE)
        write = service and service.get_characteristic(WRITE_CHARACTERISTIC)
        notify = service and service.get_characteristic(NOTIFY_CHARACTERISTIC)
        if write is None or notify is None:
            raise UnsupportedDeviceError(
                f"{address} is missing the Lights App characteristics"
            )
        return client, write, notify
    except BaseException:
        await async_disconnect(client)
        raise


async def async_disconnect(client: BleakClientWithServiceCache) -> None:
    """Release the connection, even if the proxy has already dropped it."""
    try:
        async with asyncio.timeout(GATT_TIMEOUT):
            await client.disconnect()
    except BLE_ERRORS as err:
        LOGGER.debug("Error closing Bluetooth connection: %s", err)
