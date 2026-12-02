"""Mode switches for Lights App."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import LightsAppCoordinator
from .entities import LightsAppEntity
from .utils import transformModeFromHex

MODES = {
    "stay_on": "Stay on",
    "fast_twinkling": "Fast twinkling",
    "fade_away": "Fade away",
    "twinkling_in_phase": "Twinkling in phase",
    "fade_away_in_phase": "Fade away in phase",
    "phasing": "Phasing",
    "wave": "Wave",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        LightsAppModeSwitch(entry.runtime_data, name, mode)
        for mode, name in MODES.items()
    )


class LightsAppModeSwitch(LightsAppEntity, SwitchEntity):
    """A switch for one of the controller's light modes."""

    def __init__(self, coordinator: LightsAppCoordinator, name: str, mode: str) -> None:
        super().__init__(coordinator, name)
        self._mode = mode

    @property
    def is_on(self) -> bool | None:
        state = self.coordinator.data
        return transformModeFromHex(state.modes)[self._mode] if state else None

    async def async_turn_on(self, **kwargs) -> None:
        await self.coordinator.async_set_mode(self._mode, True)

    async def async_turn_off(self, **kwargs) -> None:
        await self.coordinator.async_set_mode(self._mode, False)
