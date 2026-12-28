from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfPower, UnitOfTemperature

from . import DOMAIN, ROOMS
from .base import SimEntity


async def async_setup_entry(hass, entry, add):
    rig = hass.data[DOMAIN][entry.entry_id]
    ents = []
    for k, n in ROOMS.items():
        ents += [SimSensor(rig, k, n, "room", "Room temperature"), SimSensor(rig, k, n, "outside", "Outside temperature"), SimSensor(rig, k, n, "power", "Power")]
    add(ents)


class SimSensor(SimEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, rig, room, label, kind, what):
        super().__init__(rig)
        self.room, self.kind = room, kind
        self._attr_name, self._attr_unique_id = f"Sim {label} AC {what}", f"climate_sim_{room}_{kind}"
        if kind == "power":
            self._attr_device_class, self._attr_native_unit_of_measurement = SensorDeviceClass.POWER, UnitOfPower.WATT
        else:
            self._attr_device_class, self._attr_native_unit_of_measurement = SensorDeviceClass.TEMPERATURE, UnitOfTemperature.CELSIUS

    @property
    def native_value(self):
        if self.kind == "room":
            return self.rig.room[self.room]
        if self.kind == "outside":
            return self.rig.outside
        unit = self.rig.units.get(f"{self.room}_ac")
        return 650 if unit and unit.hvac_action in ("heating", "cooling") else 0
