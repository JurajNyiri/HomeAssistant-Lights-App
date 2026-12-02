"""Shared entity identity and availability for Lights App."""

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN
from .coordinator import LightsAppCoordinator


class LightsAppEntity(CoordinatorEntity[LightsAppCoordinator]):
    """An entity backed by a Lights App controller."""

    def __init__(self, coordinator: LightsAppCoordinator, name_suffix: str) -> None:
        super().__init__(coordinator)
        address = coordinator.address
        self._attr_name = f"Lights App {name_suffix}"
        id_suffix = "".join(name_suffix.split())
        self._attr_unique_id = f"{address}-lights app-{id_suffix}".lower()
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, slugify(f"{address}_lights_app"))},
            connections={(CONNECTION_BLUETOOTH, address)},
            name="Lights App",
            manufacturer="Lights App",
        )

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None
