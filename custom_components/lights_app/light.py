"""Power and brightness control for Lights App."""

from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entities import LightsAppEntity
from .utils import convert_device_brightness_to_ha, convert_ha_brightness_to_device


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([LightsAppLight(entry.runtime_data, "Light")])


class LightsAppLight(LightsAppEntity, LightEntity):
    """The primary light entity for a controller."""

    _attr_supported_color_modes = frozenset({ColorMode.BRIGHTNESS})
    _attr_color_mode = ColorMode.BRIGHTNESS

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        return state.is_on if state is not None else None

    @property
    def brightness(self) -> int | None:
        state = self.coordinator.data
        return convert_device_brightness_to_ha(state.brightness) if state else None

    async def async_turn_on(self, **kwargs) -> None:
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        await self.coordinator.async_set_power(
            True,
            convert_ha_brightness_to_device(brightness)
            if brightness is not None
            else None,
        )

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_power(False)
