"""Per-room choice of heating source: automatic (cheapest), air conditioner, or gas."""
from __future__ import annotations

from homeassistant.components.select import SelectEntity

from .const import DOMAIN, SOURCES
from .entity import CCEntity


async def async_setup_entry(hass, entry, async_add_entities):
    m = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([HeatingSource(m, k) for k, r in m.rooms.items() if m.ac_mode and r["ac"]])


class HeatingSource(CCEntity, SelectEntity):
    _attr_name = "Heating source"
    _attr_icon = "mdi:swap-horizontal-bold"
    _attr_options = list(SOURCES.values())

    def __init__(self, m, key):
        super().__init__(m, key)
        self._attr_unique_id = f"{m.entry.entry_id}_{key}_source"

    @property
    def current_option(self):
        return SOURCES.get(self.manager.source(self.key), SOURCES["auto"])

    async def async_select_option(self, option: str) -> None:
        key = next((k for k, v in SOURCES.items() if v == option), "auto")
        await self.manager.set_source(self.key, key)
