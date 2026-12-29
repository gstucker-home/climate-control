"""Per-room scheduled setpoint, and boiler demand."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTemperature
from homeassistant.core import callback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .entity import CCEntity


async def async_setup_entry(hass, entry, async_add_entities):
    m = hass.data[DOMAIN][entry.entry_id]
    ents = [ScheduledSetpoint(m, k) for k in m.rooms] + [HoldSensor(m, k) for k in m.rooms]
    ents += [HeatingMethod(m, k) for k, r in m.rooms.items() if m.ac_mode and r["ac"]]
    if m.ac_mode:
        ents += [EnergySensor(m, *spec) for spec in EnergySensor.SPECS]
    async_add_entities(ents)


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


class EnergySensor(CCEntity, SensorEntity):
    """Heating cost figures, in pence per kWh. Only present when air conditioning is enabled."""

    SPECS = [
        ("electric_price", "Electricity price now", "p/kWh", "mdi:flash"),
        ("gas_cost", "Gas heat cost", "p/kWh", "mdi:fire"),
        ("ac_cost", "Air conditioner heat cost", "p/kWh", "mdi:air-conditioner"),
        ("cheapest", "Cheapest heating now", None, "mdi:scale-balance"),
    ]

    def __init__(self, m, field, name, unit, icon):
        super().__init__(m, None)
        self._field = field
        self._attr_name, self._attr_icon = name, icon
        self._attr_native_unit_of_measurement = unit
        self._attr_unique_id = f"{m.entry.entry_id}_energy_{field}"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        srcs = self.manager.energy_sources()
        if srcs:
            self.async_on_remove(async_track_state_change_event(self.hass, srcs, self._source_changed))

    @callback
    def _source_changed(self, _event) -> None:
        self.async_write_ha_state()

    @property
    def native_value(self):
        v = self.manager.energy()[self._field]
        return {"ac": "Air conditioner", "gas": "Gas"}.get(v, v) if self._field == "cheapest" else v

    @property
    def extra_state_attributes(self):
        e = self.manager.energy()
        return {"outside_temperature": e["outside"], "efficiency_now": e["cop"], "price_band": e["band"], "note": e["reason"]}


class HeatingMethod(CCEntity, SensorEntity):
    """Which method is heating a room with an air conditioner right now."""
    _attr_name = "Heating method"
    _attr_icon = "mdi:swap-horizontal"

    def __init__(self, m, key):
        super().__init__(m, key)
        self._attr_unique_id = f"{m.entry.entry_id}_{key}_method"

    @property
    def native_value(self):
        return {"ac": "Air conditioner", "cool": "Cooling", "standby": "Cooling mode (waiting)", "gas": "Gas", "idle": "Not controlled"}.get(self.manager.room_method(self.key), "Gas")


class HoldSensor(CCEntity, SensorEntity):
    """When a manual temperature change or boost in this room ends (unknown when nothing is held)."""
    _attr_name = "Manual hold until"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:timer-outline"

    def __init__(self, m, key):
        super().__init__(m, key)
        self._attr_unique_id = f"{m.entry.entry_id}_{key}_hold"

    @property
    def native_value(self):
        h = self.manager.hold(self.key)
        return dt_util.parse_datetime(h["until"]) if h else None

    @property
    def extra_state_attributes(self):
        h = self.manager.hold(self.key)
        return {"temperature": h["temp"]} if h else {}
