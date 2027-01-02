"""Websocket API used by the dashboard cards."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, entity_registry as er

from .const import *
from . import energy
from .cost import parse_cop_table, parse_minutes
from .helpers import area_id, set_thermostat_area, thermostats, without_area
from homeassistant.util import slugify
from .schedule import DAYS


def _manager(hass):
    entries = hass.data.get(DOMAIN, {})
    return next(iter(entries.values()), None)


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_get)
    websocket_api.async_register_command(hass, ws_set_steps)
    websocket_api.async_register_command(hass, ws_pending)
    websocket_api.async_register_command(hass, ws_set_area)
    websocket_api.async_register_command(hass, ws_set_energy)
    websocket_api.async_register_command(hass, ws_set_options)
    websocket_api.async_register_command(hass, ws_set_thermostat)
    websocket_api.async_register_command(hass, ws_set_ac_unit)
    websocket_api.async_register_command(hass, ws_boost)
    websocket_api.async_register_command(hass, ws_set_room_target)
    websocket_api.async_register_command(hass, ws_cancel_hold)
    websocket_api.async_register_command(hass, ws_advance)
    websocket_api.async_register_command(hass, ws_usage)


@websocket_api.websocket_command({vol.Required("type"): "climate_control/get"})
@callback
def ws_get(hass, connection, msg):
    m = _manager(hass)
    if m is None:
        connection.send_error(msg["id"], "not_loaded", "Climate Control is not set up")
        return
    reg, eid = er.async_get(hass), m.entry.entry_id

    def ent(domain, uid):
        return reg.async_get_entity_id(domain, DOMAIN, f"{eid}_{uid}")

    connection.send_result(msg["id"], {
        "away": m.data["away"],
        "away_entity": ent("switch", "away"),
        "demand_entity": ent("binary_sensor", "demand"),
        "frost": m.frost,
        "boiler": m.boiler, "call_on": m.call_on,
        "min_on": m.opts.get("min_on_seconds"),
        "min_off": m.opts.get("min_off_seconds"),
        "off_delay": m.opts.get("off_delay_seconds"),
        "entry_id": eid,
        "ac_mode": m.ac_mode, "calling": [m.rooms[k]["name"] for k in m.calling_rooms()] if not m.data["away"] else [],
        "boost_delta": m.opts.get(CONF_BOOST_DELTA, BOOST_DELTA),
        "hold_minutes": m.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES),
        "cooling_entity": ent("switch", "cooling_mode") if m.ac_mode else None,
        "energy": m.energy() if m.ac_mode else None,
        **energy.status(m),
        "energy_units": [{"entity": u, "name": (hass.states.get(u).attributes.get("friendly_name") if hass.states.get(u) else u), **{k: e[k] for k in ("ac_cost", "cop", "cheapest")}}
                         for u in (m.opts.get(CONF_AC_UNITS) or []) for e in [m.energy(u)]] if m.ac_mode else [],
        "settings": _settings_payload(hass, m),
        "energy_cfg": {k: {**DEFAULTS, **m.opts}.get(k) for k in ENERGY_KEYS} if m.ac_mode else None,
        "days": DAYS,
        "rooms": [{
            "key": k, "tholds": m.room_tholds(k), "led": m.room_led(k), "sensor_offset": r["sensor_offset"], "heat_call": bool(m._lead.get(k)), "own_until": (m._own[k]["until"].isoformat() if k in m._own else None), "area_id": r["area_id"], "boiler_call": r["boiler_call"], "name": r["name"], "climate": r["climate"], "climates": r["climates"], "sensor": r["sensor"], "steps": m.room_state(k)["steps"],
            "ac": r["ac"], "ac_power": r["ac_power"], "cool_steps": m.cool_steps(k), "method": m.room_method(k), "method_entity": ent("sensor", f"{k}_method") if r["ac"] else None,
            "enabled_entity": ent("switch", f"{k}_enabled"),
            "hold_entity": ent("sensor", f"{k}_hold"), "source_entity": ent("select", f"{k}_source") if r["ac"] else None,
            "ha_entity": ent("switch", f"{k}_ha"),
            "setpoint_entity": ent("sensor", f"{k}_setpoint"),
        } for k, r in m.rooms.items()],
    })


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "climate_control/set_steps", vol.Required("room"): str, vol.Required("steps"): dict, vol.Optional("kind", default="heat"): vol.In(["heat", "cool"])})
@websocket_api.async_response
async def ws_set_steps(hass, connection, msg):
    m = _manager(hass)
    if m is None or msg["room"] not in m.rooms:
        connection.send_error(msg["id"], "not_found", "Unknown room")
        return
    try:
        await m.set_steps(msg["room"], msg["steps"], msg["kind"])
    except (ValueError, KeyError, TypeError) as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "climate_control/pending"})
@callback
def ws_pending(hass, connection, msg):
    """Thermostats that are in no area yet, so cannot be a room."""
    m = _manager(hass)
    if m is None:
        connection.send_error(msg["id"], "not_loaded", "Climate Control is not set up")
        return
    out = []
    for e in without_area(hass, m.entry.options):
        st = hass.states.get(e)
        out.append({"entity_id": e, "name": (st.attributes.get("friendly_name") if st else None) or e})
    connection.send_result(msg["id"], out)


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "climate_control/set_area", vol.Required("entity_id"): str, vol.Required("area_id"): str})
@callback
def ws_set_area(hass, connection, msg):
    """Put a thermostat in a Home Assistant area (its device, so the device's other entities go with it)."""
    if ar.async_get(hass).async_get_area(msg["area_id"]) is None or er.async_get(hass).async_get(msg["entity_id"]) is None:
        connection.send_error(msg["id"], "not_found", "Unknown area or thermostat")
        return
    set_thermostat_area(hass, msg["entity_id"], msg["area_id"])
    connection.send_result(msg["id"], {"ok": True})


ENERGY_KEYS = [CONF_GAS_PRICE, CONF_BOILER_EFF, CONF_RATE_DAY, CONF_RATE_NIGHT, CONF_NIGHT_START, CONF_NIGHT_END, CONF_RATE_PEAK, CONF_PEAK_START, CONF_PEAK_END, CONF_BATTERY_MAX_KW, CONF_AC_DRAW_W, CONF_COP_TABLE, CONF_BATTERY, CONF_BATTERY_RT, CONF_BATTERY_RESERVE, CONF_SWAP]
_PRICE = vol.All(vol.Coerce(float), vol.Range(min=0, max=200))
_PCT = vol.All(vol.Coerce(float), vol.Range(min=0, max=100))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "climate_control/set_energy",
    vol.Optional(CONF_GAS_PRICE): _PRICE, vol.Optional(CONF_RATE_DAY): _PRICE, vol.Optional(CONF_RATE_NIGHT): _PRICE, vol.Optional(CONF_RATE_PEAK): _PRICE, vol.Optional(CONF_BATTERY_MAX_KW): vol.All(vol.Coerce(float), vol.Range(min=0, max=50)), vol.Optional(CONF_AC_DRAW_W): vol.All(vol.Coerce(float), vol.Range(min=100, max=5000)), vol.Optional(CONF_PEAK_START): str, vol.Optional(CONF_PEAK_END): str,
    vol.Optional(CONF_BOILER_EFF): vol.All(vol.Coerce(float), vol.Range(min=30, max=100)),
    vol.Optional(CONF_BATTERY_RT): vol.All(vol.Coerce(float), vol.Range(min=50, max=100)),
    vol.Optional(CONF_BATTERY_RESERVE): _PCT,
    vol.Optional(CONF_SWAP): vol.All(vol.Coerce(float), vol.Range(min=0, max=120)),
    vol.Optional(CONF_NIGHT_START): str, vol.Optional(CONF_NIGHT_END): str, vol.Optional(CONF_COP_TABLE): str, vol.Optional(CONF_BATTERY): bool,
})
@websocket_api.async_response
async def ws_set_energy(hass, connection, msg):
    m = _manager(hass)
    if m is None or not m.ac_mode:
        connection.send_error(msg["id"], "not_available", "Air conditioning is not enabled")
        return
    new = {k: msg[k] for k in ENERGY_KEYS if k in msg}
    try:
        if CONF_COP_TABLE in new:
            parse_cop_table(new[CONF_COP_TABLE])
        for k in (CONF_NIGHT_START, CONF_NIGHT_END, CONF_PEAK_START, CONF_PEAK_END):
            if k in new:
                parse_minutes(new[k])
                if len(new[k].split(":")) == 2:
                    new[k] += ":00"
    except (ValueError, IndexError):
        connection.send_error(msg["id"], "invalid", "Check the efficiency table (pairs like '7: 4.5, -7: 2.8') and the times (HH:MM).")
        return
    hass.config_entries.async_update_entry(m.entry, options={**m.entry.options, **new})
    connection.send_result(msg["id"], {"saved": list(new)})



@websocket_api.websocket_command({vol.Required("type"): "climate_control/boost", vol.Required("room"): str, vol.Optional("minutes"): vol.Coerce(float)})
@websocket_api.async_response
async def ws_boost(hass, connection, msg):
    m = _manager(hass)
    if m is None or msg["room"] not in m.rooms:
        connection.send_error(msg["id"], "not_found", "Unknown room")
        return
    try:
        await m.boost(msg["room"], msg.get("minutes"))
    except ValueError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "climate_control/set_room_target", vol.Required("room"): str, vol.Required("temp"): vol.Coerce(float)})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_set_room_target(hass, connection, msg):
    """The room dial of a room led by its sensor: a timed hold of the whole room at this temperature."""
    m = _manager(hass)
    if m is None or msg["room"] not in m.rooms or m.data["away"] or not 5 <= msg["temp"] <= 30:
        connection.send_error(msg["id"], "invalid", "Cannot set that room target now")
        return
    await m.set_hold(msg["room"], round(msg["temp"] * 2) / 2)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "climate_control/cancel_hold", vol.Required("room"): str})
@websocket_api.async_response
async def ws_cancel_hold(hass, connection, msg):
    m = _manager(hass)
    if m is None or msg["room"] not in m.rooms:
        connection.send_error(msg["id"], "not_found", "Unknown room")
        return
    await m.cancel_hold(msg["room"])
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "climate_control/advance", vol.Required("room"): str})
@websocket_api.async_response
async def ws_advance(hass, connection, msg):
    m = _manager(hass)
    if m is None or msg["room"] not in m.rooms:
        connection.send_error(msg["id"], "not_found", "Unknown room")
        return
    try:
        await m.advance(msg["room"])
    except ValueError as err:
        connection.send_error(msg["id"], "invalid", str(err))
        return
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "climate_control/usage"})
@websocket_api.async_response
async def ws_usage(hass, connection, msg):
    m = _manager(hass)
    if m is None:
        connection.send_error(msg["id"], "not_found", "Climate Control is not set up")
        return
    connection.send_result(msg["id"], m.usage_report())


# ---- every setting, editable from the panel's Settings page --------------------------
NUM_OPTS = {
    CONF_FROST: (0, 15), CONF_ON_DELAY: (0, 600), CONF_MIN_ON: (0, 1800), CONF_MIN_OFF: (0, 1800), CONF_OFF_DELAY: (0, 1800),
    CONF_HEAT_START_GAP: (0, 3), CONF_HEAT_STOP_GAP: (0, 3), CONF_FLOW_TEMP: (30, 90), CONF_FLOW_DROP: (5, 30),
    CONF_HOLD_MINUTES: (0, 720), CONF_BOOST_DELTA: (0.5, 6), CONF_SWAP: (0, 120),
    CONF_BATTERY_MAX_KW: (0, 50), CONF_BATTERY_RT: (50, 100), CONF_BATTERY_RESERVE: (0, 100),
}
ENT_OPTS = {  # key: allowed domains (an empty value removes an optional entity)
    CONF_BOILER: ("switch",), CONF_OUTSIDE: ("sensor", "weather"), CONF_BATTERY_SOC: ("sensor",), CONF_BATTERY_PSENSOR: ("sensor",),
    CONF_GAS_METER: ("sensor",), CONF_ELEC_METER: ("sensor",),
}
SETTING_KEYS = list(NUM_OPTS) + list(ENT_OPTS) + [CONF_MODE, CONF_BATTERY, CONF_AC_UNITS]


def _settings_payload(hass, m):
    o = {**DEFAULTS, **m.opts}
    out = {k: o.get(k) for k in SETTING_KEYS}
    out[CONF_AC_UNITS] = list(m.opts.get(CONF_AC_UNITS) or [])
    out["thermostats"] = [{
        "entity": e, "name": (hass.states.get(e).attributes.get("friendly_name") if hass.states.get(e) else e),
        "radiator_watts": (m.opts.get(CONF_THERMOSTATS) or {}).get(e, {}).get(CONF_RAD_WATTS),
        "temp_sensor": (m.opts.get(CONF_THERMOSTATS) or {}).get(e, {}).get(CONF_SENSOR),
        "sensor_offset": (m.opts.get(CONF_THERMOSTATS) or {}).get(e, {}).get(CONF_SENSOR_OFFSET) or 0,
        "boiler_call": (m.opts.get(CONF_THERMOSTATS) or {}).get(e, {}).get(CONF_BOILER_CALL, True),
        "area_id": area_id(hass, e),
    } for e in thermostats(hass, m.opts)]
    prof = m.opts.get(CONF_AC_PROFILES) or {}
    out["ac_unit_cfg"] = [{
        "entity": u, "name": (hass.states.get(u).attributes.get("friendly_name") if hass.states.get(u) else u),
        "cop_table": (prof.get(u) or {}).get(CONF_COP_TABLE) or o.get(CONF_COP_TABLE) or DEFAULT_COP_TABLE,
        "ac_draw_w": (prof.get(u) or {}).get(CONF_AC_DRAW_W) or o.get(CONF_AC_DRAW_W) or 1000,
        "ac_power": (prof.get(u) or {}).get(CONF_AC_POWER),
    } for u in (m.opts.get(CONF_AC_UNITS) or [])]
    return out


def _entity_ok(hass, value, domains) -> bool:
    return isinstance(value, str) and value.split(".")[0] in domains and (hass.states.get(value) is not None or er.async_get(hass).async_get(value) is not None)


@websocket_api.websocket_command({vol.Required("type"): "climate_control/set_options", vol.Required("options"): dict})
@websocket_api.require_admin
@callback
def ws_set_options(hass, connection, msg):
    m = _manager(hass)
    if m is None:
        connection.send_error(msg["id"], "not_loaded", "Climate Control is not set up")
        return
    o = dict(m.entry.options)
    for k, v in msg["options"].items():
        if k in NUM_OPTS:
            try:
                f = float(v)
            except (TypeError, ValueError):
                f = None
            if f is None or not NUM_OPTS[k][0] <= f <= NUM_OPTS[k][1]:
                connection.send_error(msg["id"], "invalid", f"{k} must be a number from {NUM_OPTS[k][0]} to {NUM_OPTS[k][1]}")
                return
            o[k] = f
        elif k in ENT_OPTS:
            if v in (None, ""):
                if k == CONF_BOILER:
                    connection.send_error(msg["id"], "invalid", "A boiler switch is required")
                    return
                o.pop(k, None)
            elif _entity_ok(hass, v, ENT_OPTS[k]):
                o[k] = v
            else:
                connection.send_error(msg["id"], "invalid", f"{v} is not a suitable entity for {k}")
                return
        elif k == CONF_AC_UNITS:
            if not isinstance(v, list) or not all(_entity_ok(hass, u, ("climate",)) for u in v):
                connection.send_error(msg["id"], "invalid", "Air conditioners must be climate entities")
                return
            if v:
                o[k] = v
            else:
                o.pop(k, None)
        elif k == CONF_BATTERY:
            o[k] = bool(v)
        elif k == CONF_MODE:
            if v not in (MODE_COMBI, MODE_COMBI_AC):
                connection.send_error(msg["id"], "invalid", "Unknown heating mode")
                return
            o[k] = v
            if v == MODE_COMBI_AC:
                for dk, dv in DEFAULTS.items():
                    o.setdefault(dk, dv)  # first time on air conditioning: start from the default prices
        else:
            connection.send_error(msg["id"], "invalid", f"{k} is not a setting")
            return
    hass.config_entries.async_update_entry(m.entry, options=o)
    connection.send_result(msg["id"], {"saved": list(msg["options"])})


@websocket_api.websocket_command({
    vol.Required("type"): "climate_control/set_thermostat", vol.Required("entity"): str,
    vol.Optional("radiator_watts"): vol.Any(None, vol.Coerce(float)), vol.Optional("temp_sensor"): vol.Any(None, str), vol.Optional("sensor_offset"): vol.Any(None, vol.Coerce(float)), vol.Optional("boiler_call"): bool,
})
@websocket_api.require_admin
@callback
def ws_set_thermostat(hass, connection, msg):
    m = _manager(hass)
    if m is None or msg["entity"] not in thermostats(hass, m.opts):
        connection.send_error(msg["id"], "not_found", "Unknown thermostat")
        return
    o = dict(m.entry.options)
    mine = dict((o.get(CONF_THERMOSTATS) or {}).get(msg["entity"]) or {})
    if "radiator_watts" in msg:
        w = msg["radiator_watts"]
        if w and not 0 < w <= 10000:
            connection.send_error(msg["id"], "invalid", "Radiator output must be 1 to 10000 W")
            return
        mine.pop(CONF_RAD_WATTS, None)
        if w:
            mine[CONF_RAD_WATTS] = float(w)
    if "temp_sensor" in msg:
        t = msg["temp_sensor"]
        if t and not _entity_ok(hass, t, ("sensor",)):
            connection.send_error(msg["id"], "invalid", "The room temperature sensor must be a sensor")
            return
        mine.pop(CONF_SENSOR, None)
        if t:
            mine[CONF_SENSOR] = t
    if "sensor_offset" in msg:
        d = msg["sensor_offset"]
        if d and not -5 <= d <= 5:
            connection.send_error(msg["id"], "invalid", "The reading correction must be between -5 and +5 °C")
            return
        mine.pop(CONF_SENSOR_OFFSET, None)
        if d:
            mine[CONF_SENSOR_OFFSET] = round(float(d), 2)
    if "boiler_call" in msg:
        mine.pop(CONF_BOILER_CALL, None)
        if not msg["boiler_call"]:
            mine[CONF_BOILER_CALL] = False
    allt = {k: v for k, v in (o.get(CONF_THERMOSTATS) or {}).items() if k != msg["entity"]}
    if mine:
        allt[msg["entity"]] = mine
    hass.config_entries.async_update_entry(m.entry, options={**o, CONF_THERMOSTATS: allt})
    connection.send_result(msg["id"], {"saved": msg["entity"]})


@websocket_api.websocket_command({
    vol.Required("type"): "climate_control/set_ac_unit", vol.Required("unit"): str, vol.Required("cop_table"): str,
    vol.Required("ac_draw_w"): vol.Coerce(float), vol.Optional("ac_power"): vol.Any(None, str),
})
@websocket_api.require_admin
@callback
def ws_set_ac_unit(hass, connection, msg):
    m = _manager(hass)
    if m is None or msg["unit"] not in (m.opts.get(CONF_AC_UNITS) or []):
        connection.send_error(msg["id"], "not_found", "Unknown air conditioner")
        return
    try:
        parse_cop_table(msg["cop_table"])
    except (ValueError, IndexError):
        connection.send_error(msg["id"], "invalid", "Check the efficiency table (pairs like '7: 4.5, -7: 2.8')")
        return
    if not 100 <= msg["ac_draw_w"] <= 5000:
        connection.send_error(msg["id"], "invalid", "Typical draw must be 100 to 5000 W")
        return
    if msg.get("ac_power") and not _entity_ok(hass, msg["ac_power"], ("sensor",)):
        connection.send_error(msg["id"], "invalid", "The power sensor must be a sensor")
        return
    prof = {CONF_COP_TABLE: msg["cop_table"], CONF_AC_DRAW_W: msg["ac_draw_w"]}
    if msg.get("ac_power"):
        prof[CONF_AC_POWER] = msg["ac_power"]
    o = dict(m.entry.options)
    hass.config_entries.async_update_entry(m.entry, options={**o, CONF_AC_PROFILES: {**(o.get(CONF_AC_PROFILES) or {}), msg["unit"]: prof}})
    connection.send_result(msg["id"], {"saved": msg["unit"]})
