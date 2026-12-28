"""Away mode, and per-room Enabled / Use HA schedule switches."""
from __future__ import annotations

from homeassistant.components.switch import SwitchEntity

from .const import DOMAIN
from .entity import CCEntity


async def async_setup_entry(hass, entry, async_add_entities):
    m = hass.data[DOMAIN][entry.entry_id]
    ents = [AwaySwitch(m)] + ([CoolingModeSwitch(m)] if m.ac_mode else [])
    for key in m.rooms:
        ents += [RoomSwitch(m, key, "enabled", "Enabled", "mdi:power"), RoomSwitch(m, key, "ha", "Use HA schedule", "mdi:calendar-clock")]
    async_add_entities(ents)


class AwaySwitch(CCEntity, SwitchEntity):
    _attr_name = "Away mode"
    _attr_icon = "mdi:airplane"

    def __init__(self, m):
        super().__init__(m, None)
        self._attr_unique_id = f"{m.entry.entry_id}_away"

    @property
    def is_on(self):
        return self.manager.data["away"]

    async def async_turn_on(self, **kw):
        await self.manager.set_away(True)

    async def async_turn_off(self, **kw):
        await self.manager.set_away(False)


class RoomSwitch(CCEntity, SwitchEntity):
    def __init__(self, m, key, flag, name, icon):
        super().__init__(m, key)
        self.flag, self._attr_name, self._attr_icon = flag, name, icon
        self._attr_unique_id = f"{m.entry.entry_id}_{key}_{flag}"

    @property
    def is_on(self):
        return self.manager.room_state(self.key)[self.flag]

    async def async_turn_on(self, **kw):
        await self.manager.set_flag(self.key, self.flag, True)

    async def async_turn_off(self, **kw):
        await self.manager.set_flag(self.key, self.flag, False)


class CoolingModeSwitch(CCEntity, SwitchEntity):
    _attr_name = "Cooling mode"
    _attr_icon = "mdi:snowflake"

    def __init__(self, m):
        super().__init__(m, None)
        self._attr_unique_id = f"{m.entry.entry_id}_cooling_mode"

    @property
    def is_on(self):
        return self.manager.cooling_mode

    async def async_turn_on(self, **kw):
        await self.manager.set_cooling_mode(True)

    async def async_turn_off(self, **kw):
        await self.manager.set_cooling_mode(False)
