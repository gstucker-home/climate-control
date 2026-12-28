"""Per-room scheduled setpoint, and boiler demand."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTemperature

from .const import DOMAIN
from .entity import CCEntity


async def async_setup_entry(hass, entry, async_add_entities):
    m = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([ScheduledSetpoint(m, k) for k in m.rooms])


class ScheduledSetpoint(CCEntity, SensorEntity):
    _attr_name = "Scheduled setpoint"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, m, key):
        super().__init__(m, key)
        self._attr_unique_id = f"{m.entry.entry_id}_{key}_setpoint"

    @property
    def native_value(self):
        return self.manager.scheduled_temp(self.key)
