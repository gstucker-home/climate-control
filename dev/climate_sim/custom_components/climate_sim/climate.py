from homeassistant.components.climate import ClimateEntity, ClimateEntityFeature, HVACAction, HVACMode
from homeassistant.const import UnitOfTemperature

from . import ROOMS
from .base import SimEntity

AC_MODES = [HVACMode.OFF, HVACMode.HEAT, HVACMode.COOL, HVACMode.AUTO, HVACMode.DRY, HVACMode.FAN_ONLY]
TRV_MODES = [HVACMode.OFF, HVACMode.HEAT, HVACMode.AUTO]


async def async_setup_entry(hass, entry, add):
    from . import DOMAIN
    rig = hass.data[DOMAIN][entry.entry_id]
    ents = [SimClimate(rig, f"{k}_ac", f"Sim {n} AC", k, True) for k, n in ROOMS.items()]
    ents.append(SimClimate(rig, "test_trv", "Sim Test TRV", "lounge", False))
    for e in ents:
        rig.units[e.key] = e
    add(ents)


class SimClimate(SimEntity, ClimateEntity):
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF

    def __init__(self, rig, key, name, room, is_ac):
        super().__init__(rig)
        self.key, self.room, self.is_ac = key, room, is_ac
        self._attr_name, self._attr_unique_id = name, f"climate_sim_{key}"
        self._attr_hvac_modes = AC_MODES if is_ac else TRV_MODES
        self._attr_min_temp, self._attr_max_temp = (16.0, 31.0) if is_ac else (5.0, 30.0)
        self._mode = HVACMode.OFF if is_ac else HVACMode.AUTO
        self._target = 21.0 if is_ac else 16.0

    @property
    def hvac_mode(self):
        return self._mode

    @property
    def target_temperature(self):
        return self._target

    @property
    def current_temperature(self):
        return self.rig.room[self.room]

    @property
    def hvac_action(self):
        cur = self.current_temperature
        if self._mode == HVACMode.OFF:
            return HVACAction.OFF
        if self._mode in (HVACMode.HEAT, HVACMode.AUTO):
            return HVACAction.HEATING if cur < self._target else HVACAction.IDLE
        if self._mode == HVACMode.COOL:
            return HVACAction.COOLING if cur > self._target else HVACAction.IDLE
        return {HVACMode.DRY: HVACAction.DRYING, HVACMode.FAN_ONLY: HVACAction.FAN}.get(self._mode, HVACAction.IDLE)

    @property
    def extra_state_attributes(self):
        return {"outdoor_temperature": self.rig.outside} if self.is_ac else {}

    async def async_set_hvac_mode(self, hvac_mode):
        self._mode = hvac_mode
        self.rig.signal()

    async def async_set_temperature(self, **kwargs):
        if kwargs.get("temperature") is not None:
            self._target = float(kwargs["temperature"])
        if kwargs.get("hvac_mode"):
            self._mode = kwargs["hvac_mode"]
        self.rig.signal()
