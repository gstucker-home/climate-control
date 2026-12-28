"""Boiler demand."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity

from .const import DOMAIN
from .entity import CCEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([BoilerDemand(hass.data[DOMAIN][entry.entry_id])])


class BoilerDemand(CCEntity, BinarySensorEntity):
    _attr_name = "Boiler demand"
    _attr_icon = "mdi:fire"

    def __init__(self, m):
        super().__init__(m, None)
        self._attr_unique_id = f"{m.entry.entry_id}_demand"

    @property
    def is_on(self):
        return self.manager.demand()
