from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity

from . import DOMAIN, ROOMS
from .base import SimEntity


async def async_setup_entry(hass, entry, add):
    rig = hass.data[DOMAIN][entry.entry_id]
    add([SimOperating(rig, k, n) for k, n in ROOMS.items()])


class SimOperating(SimEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, rig, room, label):
        super().__init__(rig)
        self.room = room
        self._attr_name, self._attr_unique_id = f"Sim {label} AC Operating status", f"climate_sim_{room}_operating"

    @property
    def is_on(self):
        unit = self.rig.units.get(f"{self.room}_ac")
        return bool(unit and unit.hvac_action in ("heating", "cooling"))
