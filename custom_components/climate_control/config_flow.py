"""Config flow: boiler settings, then add/remove rooms from the options menu."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector as sel
from homeassistant.util import slugify

from .const import *
from .cost import parse_cop_table
from .helpers import default_name as _default_name, pending_rooms, room_climates as _climates, unique_name as _unique_name, used_climates


class ClimateControlFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            self._opts = {**DEFAULTS, **user_input, CONF_ROOMS: []}
            if user_input[CONF_MODE] == MODE_COMBI_AC:
                return await self.async_step_energy()
            return await self.async_step_usage()
        return self.async_show_form(step_id="user", data_schema=_settings_schema({}))

    async def async_step_usage(self, user_input=None):
        """Optional: the energy supplier's (or a smart meter's) previous-day gas and electricity sensors."""
        if user_input is not None:
            self._opts = _merge(self._opts, user_input, USAGE_KEYS)
            return await self.async_step_rooms()
        return self.async_show_form(step_id="usage", data_schema=_usage_schema(self._opts))

    async def async_step_rooms(self, user_input=None):
        """Offer to make a room for every thermostat found, grouped by Home Assistant area."""
        planned = pending_rooms(self.hass, self._opts)
        if not planned:
            return self.async_create_entry(title="Climate Control", data={}, options=self._opts)
        if user_input is not None:
            if user_input["confirm"]:
                self._opts = {**self._opts, CONF_ROOMS: list(self._opts.get(CONF_ROOMS, [])) + planned}
            return self.async_create_entry(title="Climate Control", data={}, options=self._opts)
        listing = "\n".join(f"- {p[CONF_ROOM_NAME]}: " + ", ".join(p[CONF_CLIMATES]) for p in planned)
        return self.async_show_form(step_id="rooms", data_schema=vol.Schema({vol.Required("confirm", default=True): bool}), description_placeholders={"rooms": listing})

    async def async_step_energy(self, user_input=None):
        if user_input is not None:
            self._opts = _merge(self._opts, user_input, PRICE_KEYS)
            return await self.async_step_battery()
        return self.async_show_form(step_id="energy", data_schema=_prices_schema({**DEFAULTS, **self._opts}))

    async def async_step_battery(self, user_input=None):
        if user_input is not None:
            self._opts = _merge(self._opts, user_input, BATTERY_KEYS)
            return await self.async_step_ac()
        return self.async_show_form(step_id="battery", data_schema=_battery_schema({**DEFAULTS, **self._opts}))

    async def async_step_ac(self, user_input=None):
        if user_input is not None:
            self._opts = _merge(self._opts, user_input, AC_KEYS)
            self._queue = _missing_profiles(self._opts)
            return await self._next_unit()
        return self.async_show_form(step_id="ac", data_schema=_ac_schema({**DEFAULTS, **self._opts}))

    async def _next_unit(self):
        if self._queue:
            self._unit = self._queue.pop(0)
            return self.async_show_form(step_id="ac_unit_details", data_schema=_unit_schema({**DEFAULTS, **self._opts}, self._unit), description_placeholders={"unit": _unit_name(self.hass, self._unit)})
        return await self.async_step_usage()

    async def async_step_ac_unit_details(self, user_input=None):
        errors = _ac_errors(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            self._opts = _save_profile(self._opts, self._unit, user_input)
            return await self._next_unit()
        return self.async_show_form(step_id="ac_unit_details", data_schema=_unit_schema({**DEFAULTS, **self._opts}, self._unit), errors=errors, description_placeholders={"unit": _unit_name(self.hass, self._unit)})

    @staticmethod
    def async_get_options_flow(entry):
        return OptionsFlow()


def _settings_schema(o):
    return vol.Schema({
        vol.Required(CONF_MODE, default=o.get(CONF_MODE, MODE_COMBI)): sel.SelectSelector(sel.SelectSelectorConfig(
            options=[MODE_COMBI, MODE_COMBI_AC], translation_key="heating_mode", mode=sel.SelectSelectorMode.LIST)),
        vol.Required(CONF_BOILER, default=o.get(CONF_BOILER, vol.UNDEFINED)): sel.EntitySelector(sel.EntitySelectorConfig(domain="switch")),
        vol.Required(CONF_FROST, default=o.get(CONF_FROST, 7.0)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=15, step=0.5, unit_of_measurement="°C")),
        vol.Required(CONF_MIN_ON, default=o.get(CONF_MIN_ON, 3)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="min")),
        vol.Required(CONF_MIN_OFF, default=o.get(CONF_MIN_OFF, 1)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="min")),
        vol.Required(CONF_OFF_DELAY, default=o.get(CONF_OFF_DELAY, 1)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="min")),
        vol.Required(CONF_HEAT_START_GAP, default=o.get(CONF_HEAT_START_GAP, 0.5)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=3, step=0.1, unit_of_measurement="°C")),
        vol.Required(CONF_HEAT_STOP_GAP, default=o.get(CONF_HEAT_STOP_GAP, 0.0)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=3, step=0.1, unit_of_measurement="°C")),
        vol.Required(CONF_FLOW_TEMP, default=o.get(CONF_FLOW_TEMP, 74.0)): sel.NumberSelector(sel.NumberSelectorConfig(min=30, max=90, step=1, unit_of_measurement="°C")),
        vol.Required(CONF_FLOW_DROP, default=o.get(CONF_FLOW_DROP, 20.0)): sel.NumberSelector(sel.NumberSelectorConfig(min=5, max=30, step=1, unit_of_measurement="°C")),
    })


def _clean(user_input):
    """Drop empty optional entity fields so they are really unset."""
    return {k: v for k, v in user_input.items() if v not in (None, "")}


PRICE_KEYS = [CONF_GAS_PRICE, CONF_BOILER_EFF, CONF_RATE_DAY, CONF_RATE_NIGHT, CONF_NIGHT_START, CONF_NIGHT_END, CONF_RATE_PEAK, CONF_PEAK_START, CONF_PEAK_END]
USAGE_KEYS = [CONF_GAS_METER, CONF_ELEC_METER]
BATTERY_KEYS = [CONF_BATTERY, CONF_BATTERY_SOC, CONF_BATTERY_PSENSOR, CONF_BATTERY_MAX_KW, CONF_BATTERY_RT, CONF_BATTERY_RESERVE]
AC_KEYS = [CONF_OUTSIDE, CONF_AC_UNITS, CONF_SWAP]


def _merge(base, user_input, keys):
    """Replace one group of settings. Optional entity fields left empty become unset."""
    out = {k: v for k, v in base.items() if k not in keys}
    out.update({k: v for k, v in _clean(user_input).items() if k in keys})
    return out


def _ac_errors(user_input):
    try:
        parse_cop_table(user_input[CONF_COP_TABLE])
    except (ValueError, KeyError):
        return {CONF_COP_TABLE: "bad_cop_table"}
    return {}


def _opt(o, key):
    return vol.Optional(key, description={"suggested_value": o.get(key)}) if o.get(key) else vol.Optional(key)


def _num(lo, hi, step, unit):
    return sel.NumberSelector(sel.NumberSelectorConfig(min=lo, max=hi, step=step, unit_of_measurement=unit, mode=sel.NumberSelectorMode.BOX))


def _missing_profiles(o):
    have = o.get(CONF_AC_PROFILES) or {}
    return [u for u in (o.get(CONF_AC_UNITS) or []) if u not in have]


def _unit_schema(o, unit):
    p = (o.get(CONF_AC_PROFILES) or {}).get(unit, {})
    power = vol.Optional(CONF_AC_POWER, description={"suggested_value": p.get(CONF_AC_POWER)}) if p.get(CONF_AC_POWER) else vol.Optional(CONF_AC_POWER)
    return vol.Schema({
        vol.Required(CONF_COP_TABLE, default=p.get(CONF_COP_TABLE) or o.get(CONF_COP_TABLE) or DEFAULT_COP_TABLE): sel.TextSelector(sel.TextSelectorConfig(multiline=True)),
        vol.Required(CONF_AC_DRAW_W, default=p.get(CONF_AC_DRAW_W) or o.get(CONF_AC_DRAW_W) or 1000): _num(100, 5000, 50, "W"),
        power: sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="power")),
    })


def _save_profile(o, unit, user_input):
    prof = {CONF_COP_TABLE: user_input[CONF_COP_TABLE], CONF_AC_DRAW_W: float(user_input[CONF_AC_DRAW_W])}
    if user_input.get(CONF_AC_POWER):
        prof[CONF_AC_POWER] = user_input[CONF_AC_POWER]
    profiles = {**(o.get(CONF_AC_PROFILES) or {}), unit: prof}
    return {**o, CONF_AC_PROFILES: profiles}


def _unit_options(hass, o):
    out = []
    for u in o.get(CONF_AC_UNITS) or []:
        st = hass.states.get(u)
        out.append(sel.SelectOptionDict(value=u, label=(st.attributes.get("friendly_name") if st else None) or u))
    return out


def _unit_name(hass, unit):
    st = hass.states.get(unit)
    return (st.attributes.get("friendly_name") if st else None) or unit


def _prices_schema(o):
    return vol.Schema({
        vol.Required(CONF_GAS_PRICE, default=o[CONF_GAS_PRICE]): _num(0, 100, 0.01, "p/kWh"),
        vol.Required(CONF_BOILER_EFF, default=o[CONF_BOILER_EFF]): _num(30, 100, 1, "%"),
        vol.Required(CONF_RATE_DAY, default=o[CONF_RATE_DAY]): _num(0, 200, 0.01, "p/kWh"),
        vol.Required(CONF_RATE_NIGHT, default=o[CONF_RATE_NIGHT]): _num(0, 200, 0.01, "p/kWh"),
        vol.Required(CONF_NIGHT_START, default=o[CONF_NIGHT_START]): sel.TimeSelector(),
        vol.Required(CONF_NIGHT_END, default=o[CONF_NIGHT_END]): sel.TimeSelector(),
        vol.Required(CONF_RATE_PEAK, default=o.get(CONF_RATE_PEAK, 0.0)): _num(0, 200, 0.01, "p/kWh"),
        vol.Required(CONF_PEAK_START, default=o.get(CONF_PEAK_START, "16:00:00")): sel.TimeSelector(),
        vol.Required(CONF_PEAK_END, default=o.get(CONF_PEAK_END, "19:00:00")): sel.TimeSelector(),
    })


def _usage_schema(o):
    return vol.Schema({
        _opt(o, CONF_GAS_METER): sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="energy")),
        _opt(o, CONF_ELEC_METER): sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="energy")),
    })


def _battery_schema(o):
    return vol.Schema({
        vol.Required(CONF_BATTERY, default=o.get(CONF_BATTERY, False)): sel.BooleanSelector(),
        _opt(o, CONF_BATTERY_SOC): sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="battery")),
        _opt(o, CONF_BATTERY_PSENSOR): sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="power")),
        vol.Required(CONF_BATTERY_MAX_KW, default=o.get(CONF_BATTERY_MAX_KW, 0.0)): _num(0, 50, 0.1, "kW"),
        vol.Required(CONF_BATTERY_RT, default=o[CONF_BATTERY_RT]): _num(50, 100, 1, "%"),
        vol.Required(CONF_BATTERY_RESERVE, default=o[CONF_BATTERY_RESERVE]): _num(0, 100, 1, "%"),
    })


def _ac_schema(o):
    return vol.Schema({
        _opt(o, CONF_AC_UNITS): sel.EntitySelector(sel.EntitySelectorConfig(domain="climate", multiple=True)),
        _opt(o, CONF_OUTSIDE): sel.EntitySelector(sel.EntitySelectorConfig(domain=["sensor", "weather"])),
        vol.Required(CONF_SWAP, default=o.get(CONF_SWAP, SWAP_MINUTES)): _num(0, 120, 1, "min"),
    })


class OptionsFlow(config_entries.OptionsFlow):
    def _used(self, skip: str | None = None) -> list[str]:
        return used_climates(self.config_entry.options, skip)

    async def async_step_init(self, user_input=None):
        menu = ["add_all", "add_room", "edit_room", "remove_room", "settings", "manual", "usage"]
        if self.config_entry.options.get(CONF_MODE) == MODE_COMBI_AC:
            menu += ["energy", "battery", "ac", "ac_unit"]
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_settings(self, user_input=None):
        o = dict(self.config_entry.options)
        if user_input is not None:
            self._pending = {**o, **user_input}
            if user_input[CONF_MODE] == MODE_COMBI_AC and CONF_GAS_PRICE not in o:
                self._chain = True  # switching to air conditioning: ask for prices, battery and air conditioning in turn
                return await self.async_step_energy()
            return self.async_create_entry(data=self._pending)
        return self.async_show_form(step_id="settings", data_schema=_settings_schema(o))

    def _base(self):
        return getattr(self, "_pending", None) or dict(self.config_entry.options)

    async def _finish(self, base, user_input, keys, next_step):
        merged = _merge(base, user_input, keys)
        if getattr(self, "_chain", False):
            self._pending = merged
            return await next_step()
        return self.async_create_entry(data=merged)

    async def async_step_energy(self, user_input=None):
        base = self._base()
        if user_input is not None:
            return await self._finish(base, user_input, PRICE_KEYS, self.async_step_battery)
        return self.async_show_form(step_id="energy", data_schema=_prices_schema({**DEFAULTS, **base}))

    async def async_step_battery(self, user_input=None):
        base = self._base()
        if user_input is not None:
            return await self._finish(base, user_input, BATTERY_KEYS, self.async_step_ac)
        return self.async_show_form(step_id="battery", data_schema=_battery_schema({**DEFAULTS, **base}))

    async def async_step_ac(self, user_input=None):
        base = self._base()
        if user_input is not None:
            merged = _merge(base, user_input, AC_KEYS)
            self._queue = _missing_profiles(merged)
            if self._queue:  # new air conditioners: ask for each one's COP table and draw
                self._pending = merged
                self._unit = self._queue.pop(0)
                return self._unit_form(merged)
            return self.async_create_entry(data=merged)
        return self.async_show_form(step_id="ac", data_schema=_ac_schema({**DEFAULTS, **base}))

    def _unit_form(self, base, errors=None):
        return self.async_show_form(step_id="ac_unit_details", data_schema=_unit_schema({**DEFAULTS, **base}, self._unit), errors=errors or {}, description_placeholders={"unit": _unit_name(self.hass, self._unit)})

    async def async_step_ac_unit(self, user_input=None):
        base = self._base()
        if not base.get(CONF_AC_UNITS):
            return self.async_abort(reason="no_ac_units")
        if user_input is not None:
            self._unit, self._queue = user_input["unit"], []
            return self._unit_form(base)
        return self.async_show_form(step_id="ac_unit", data_schema=vol.Schema({
            vol.Required("unit", default=base[CONF_AC_UNITS][0]): sel.SelectSelector(sel.SelectSelectorConfig(options=_unit_options(self.hass, base))),
        }))

    async def async_step_ac_unit_details(self, user_input=None):
        base = self._base()
        errors = _ac_errors(user_input) if user_input is not None else {}
        if user_input is None or errors:
            return self._unit_form(base, errors)
        merged = _save_profile(base, self._unit, user_input)
        if getattr(self, "_queue", None):
            self._pending = merged
            self._unit = self._queue.pop(0)
            return self._unit_form(merged)
        return self.async_create_entry(data=merged)

    async def async_step_usage(self, user_input=None):
        base = self._base()
        if user_input is not None:
            return self.async_create_entry(data=_merge(base, user_input, USAGE_KEYS))
        return self.async_show_form(step_id="usage", data_schema=_usage_schema(base))

    async def async_step_manual(self, user_input=None):
        o = dict(self.config_entry.options)
        if user_input is not None:
            return self.async_create_entry(data={**o, **{k: float(v) for k, v in user_input.items()}})
        return self.async_show_form(step_id="manual", data_schema=vol.Schema({
            vol.Required(CONF_HOLD_MINUTES, default=o.get(CONF_HOLD_MINUTES, HOLD_MINUTES)): _num(0, 720, 5, "min"),
            vol.Required(CONF_BOOST_DELTA, default=o.get(CONF_BOOST_DELTA, BOOST_DELTA)): _num(0.5, 6, 0.5, "°C"),
        }))

    # ---- add rooms ----------------------------------------------------
    async def async_step_add_room(self, user_input=None):
        """Step 1: pick one or more thermostats for the room."""
        if user_input is not None:
            self._picked = user_input[CONF_CLIMATES]
            return await self.async_step_add_room_name()
        return self.async_show_form(step_id="add_room", data_schema=vol.Schema({
            vol.Required(CONF_CLIMATES): sel.EntitySelector(sel.EntitySelectorConfig(domain="climate", multiple=True, exclude_entities=self._used())),
        }))

    async def async_step_add_room_name(self, user_input=None):
        """Step 2: name the room, and optionally choose its temperature sensor."""
        o = dict(self.config_entry.options)
        rooms = list(o.get(CONF_ROOMS, []))
        taken = {slugify(r[CONF_ROOM_NAME]) for r in rooms}
        schema = lambda default: vol.Schema({
            vol.Required(CONF_ROOM_NAME, default=default): str,
            vol.Optional(CONF_SENSOR): sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="temperature")),
        })
        if user_input is not None:
            name = user_input[CONF_ROOM_NAME].strip()
            if slugify(name) in taken:
                return self.async_show_form(step_id="add_room_name", data_schema=schema(_unique_name(name, taken)), errors={CONF_ROOM_NAME: "name_exists"})
            room = {CONF_ROOM_NAME: name, CONF_CLIMATES: list(self._picked)}
            if user_input.get(CONF_SENSOR):
                room[CONF_SENSOR] = user_input[CONF_SENSOR]
            return self.async_create_entry(data={**o, CONF_ROOMS: rooms + [room]})
        return self.async_show_form(step_id="add_room_name", data_schema=schema(_unique_name(_default_name(self.hass, self._picked[0]), taken)))

    async def async_step_add_all(self, user_input=None):
        """Add every thermostat not yet in a room, grouped by Home Assistant area."""
        o = dict(self.config_entry.options)
        planned = pending_rooms(self.hass, o)
        if not planned:
            return self.async_abort(reason="no_new_thermostats")
        if user_input is not None:
            return self.async_create_entry(data={**o, CONF_ROOMS: list(o.get(CONF_ROOMS, [])) + planned})
        listing = "\n".join(f"- {p[CONF_ROOM_NAME]}: " + ", ".join(p[CONF_CLIMATES]) for p in planned)
        return self.async_show_form(step_id="add_all", data_schema=vol.Schema({vol.Required("confirm", default=True): bool}), description_placeholders={"rooms": listing})

    # ---- edit a room ---------------------------------------------------
    async def async_step_edit_room(self, user_input=None):
        rooms = self.config_entry.options.get(CONF_ROOMS, [])
        if not rooms:
            return self.async_abort(reason="no_rooms")
        if user_input is not None:
            self._editing = user_input["room"]
            return await self.async_step_edit_room_details()
        return self.async_show_form(step_id="edit_room", data_schema=vol.Schema({
            vol.Required("room"): sel.SelectSelector(sel.SelectSelectorConfig(options=[r[CONF_ROOM_NAME] for r in rooms])),
        }))

    async def async_step_edit_room_details(self, user_input=None):
        o = dict(self.config_entry.options)
        rooms = list(o.get(CONF_ROOMS, []))
        cur = next(r for r in rooms if r[CONF_ROOM_NAME] == self._editing)
        if user_input is not None:
            new = {CONF_ROOM_NAME: self._editing, CONF_CLIMATES: user_input[CONF_CLIMATES]}
            if user_input.get(CONF_SENSOR):
                new[CONF_SENSOR] = user_input[CONF_SENSOR]
            if user_input.get(CONF_RAD_WATTS):
                new[CONF_RAD_WATTS] = float(user_input[CONF_RAD_WATTS])
            if user_input.get(CONF_AC):
                new[CONF_AC] = user_input[CONF_AC]
                if user_input.get(CONF_AC_POWER):
                    new[CONF_AC_POWER] = user_input[CONF_AC_POWER]
            return self.async_create_entry(data={**o, CONF_ROOMS: [new if r is cur else r for r in rooms]})
        sensor_key = vol.Optional(CONF_SENSOR, description={"suggested_value": cur.get(CONF_SENSOR)}) if cur.get(CONF_SENSOR) else vol.Optional(CONF_SENSOR)
        fields = {
            vol.Required(CONF_CLIMATES, default=_climates(cur)): sel.EntitySelector(sel.EntitySelectorConfig(domain="climate", multiple=True, exclude_entities=self._used(skip=self._editing))),
            sensor_key: sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="temperature")),
        }
        fields[vol.Optional(CONF_RAD_WATTS, description={"suggested_value": cur.get(CONF_RAD_WATTS)}) if cur.get(CONF_RAD_WATTS) else vol.Optional(CONF_RAD_WATTS)] = sel.NumberSelector(
            sel.NumberSelectorConfig(min=0, max=10000, step=50, unit_of_measurement="W"))
        units = o.get(CONF_AC_UNITS) or []
        if o.get(CONF_MODE) == MODE_COMBI_AC and units:
            fields[vol.Optional(CONF_AC, description={"suggested_value": cur.get(CONF_AC)}) if cur.get(CONF_AC) else vol.Optional(CONF_AC)] = sel.EntitySelector(
                sel.EntitySelectorConfig(domain="climate", include_entities=units))
            fields[vol.Optional(CONF_AC_POWER, description={"suggested_value": cur.get(CONF_AC_POWER)}) if cur.get(CONF_AC_POWER) else vol.Optional(CONF_AC_POWER)] = sel.EntitySelector(
                sel.EntitySelectorConfig(domain="sensor", device_class="power"))
        return self.async_show_form(step_id="edit_room_details", data_schema=vol.Schema(fields), description_placeholders={"room": self._editing})

    async def async_step_remove_room(self, user_input=None):
        o = dict(self.config_entry.options)
        rooms = o.get(CONF_ROOMS, [])
        if user_input is not None:
            keep = [r for r in rooms if r[CONF_ROOM_NAME] not in user_input["remove"]]
            return self.async_create_entry(data={**o, CONF_ROOMS: keep})
        return self.async_show_form(step_id="remove_room", data_schema=vol.Schema({
            vol.Required("remove", default=[]): sel.SelectSelector(sel.SelectSelectorConfig(options=[r[CONF_ROOM_NAME] for r in rooms], multiple=True)),
        }))
