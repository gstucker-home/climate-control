from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import UnitOfTemperature

from . import DOMAIN, ROOMS
from .base import SimEntity


async def async_setup_entry(hass, entry, add):
    rig = hass.data[DOMAIN][entry.entry_id]
    add([SimNumber(rig, f"room_{k}", f"Sim {n} room temperature", k) for k, n in ROOMS.items()] + [SimNumber(rig, "outside", "Sim outside temperature", None)])


class SimNumber(SimEntity, NumberEntity):
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_mode = NumberMode.BOX
    _attr_native_step = 0.1
    _attr_native_min_value = -20
    _attr_native_max_value = 40

    def __init__(self, rig, key, name, room):
        super().__init__(rig)
        self.room = room
        self._attr_name, self._attr_unique_id = name, f"climate_sim_{key}"

    @property
    def native_value(self):
        return self.rig.outside if self.room is None else self.rig.room[self.room]

    async def async_set_native_value(self, value):
        if self.room is None:
            self.rig.outside = value
        else:
            self.rig.room[self.room] = value
        self.rig.signal()
