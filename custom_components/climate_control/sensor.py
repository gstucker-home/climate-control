"""Per-room scheduled setpoint, and boiler demand."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfEnergy, UnitOfTemperature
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
    ents += [DailySensor(m, *spec) for spec in DailySensor.SPECS if m.ac_mode or not spec[0].startswith("ac_")]
    ents += [RoomGasToday(m, k) for k, r in m.rooms.items() if r.get("rad_watts")]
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
        return {"outside_temperature": e["outside"], "efficiency_now": e["cop"], "price_band": e["band"], "energy_source": e["source"], "note": e["reason"]}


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
        if h:
            return dt_util.parse_datetime(h["until"])
        th = self.manager.room_tholds(self.key)  # a room with several thermostats: the last of their own holds to end
        return max(dt_util.parse_datetime(t["until"]) for t in th) if th else None

    @property
    def extra_state_attributes(self):
        h = self.manager.hold(self.key)
        if h:
            return {"temperature": h["temp"]}
        th = self.manager.room_tholds(self.key)
        return {"held": {t["entity"]: t["temp"] for t in th}} if th else {}


class DailySensor(CCEntity, SensorEntity):
    """Today's running totals, reset at midnight. Handy for graphs, automations and the Energy dashboard."""

    E, TI = SensorDeviceClass.ENERGY, SensorStateClass.TOTAL_INCREASING
    SPECS = [
        ("boiler_hours", "Boiler on-time today", "h", None, TI, "mdi:fire"),
        ("boiler_starts", "Boiler starts today", None, None, TI, "mdi:counter"),
        ("gas_heat_kwh", "Gas for heating today (estimate)", UnitOfEnergy.KILO_WATT_HOUR, E, TI, "mdi:fire"),
        ("ac_kwh", "Air conditioner electricity today", UnitOfEnergy.KILO_WATT_HOUR, E, TI, "mdi:air-conditioner"),
        ("ac_cost", "Air conditioner cost today", "GBP", SensorDeviceClass.MONETARY, None, "mdi:currency-gbp"),
        ("ac_saving", "Air conditioner saving against gas today", "GBP", SensorDeviceClass.MONETARY, None, "mdi:piggy-bank-outline"),
    ]

    def __init__(self, m, field, name, unit, dclass, sclass, icon):
        super().__init__(m, None)
        self._field = field
        self._attr_name, self._attr_icon = name, icon
        self._attr_native_unit_of_measurement, self._attr_device_class, self._attr_state_class = unit, dclass, sclass
        self._attr_unique_id = f"{m.entry.entry_id}_today_{field}"

    @property
    def native_value(self):
        return self.manager.today()[self._field]


class RoomGasToday(CCEntity, SensorEntity):
    """Estimated gas a room's radiators used today, from its radiator output and the time it called for heat."""
    _attr_name = "Gas for heating today (estimate)"
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:fire"

    def __init__(self, m, key):
        super().__init__(m, key)
        self._attr_unique_id = f"{m.entry.entry_id}_{key}_gas_today"

    @property
    def native_value(self):
        return self.manager.today()["room_gas"].get(self.key, 0.0)
