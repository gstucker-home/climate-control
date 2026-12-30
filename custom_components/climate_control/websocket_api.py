"""Websocket API used by the dashboard cards."""
from __future__ import annotations

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import *
from .cost import parse_cop_table, parse_minutes
from .helpers import pending_rooms, unique_name, used_climates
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
    websocket_api.async_register_command(hass, ws_add_rooms)
    websocket_api.async_register_command(hass, ws_set_energy)
    websocket_api.async_register_command(hass, ws_boost)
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
        "min_on": m.opts.get("min_on_minutes"),
        "min_off": m.opts.get("min_off_minutes"),
        "off_delay": m.opts.get("off_delay_minutes"),
        "entry_id": eid,
        "ac_mode": m.ac_mode, "calling": [m.rooms[k]["name"] for k in m.calling_rooms()] if not m.data["away"] else [],
        "boost_delta": m.opts.get(CONF_BOOST_DELTA, BOOST_DELTA),
        "cooling_entity": ent("switch", "cooling_mode") if m.ac_mode else None,
        "energy": m.energy() if m.ac_mode else None,
        "energy_units": [{"entity": u, "name": (hass.states.get(u).attributes.get("friendly_name") if hass.states.get(u) else u), **{k: e[k] for k in ("ac_cost", "cop", "cheapest")}}
                         for u in (m.opts.get(CONF_AC_UNITS) or []) for e in [m.energy(u)]] if m.ac_mode else [],
        "energy_cfg": {k: {**DEFAULTS, **m.opts}.get(k) for k in ENERGY_KEYS} if m.ac_mode else None,
        "days": DAYS,
        "rooms": [{
            "key": k, "name": r["name"], "climate": r["climate"], "climates": r["climates"], "sensor": r["sensor"], "steps": m.room_state(k)["steps"],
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
    m = _manager(hass)
    if m is None:
        connection.send_error(msg["id"], "not_loaded", "Climate Control is not set up")
        return
    connection.send_result(msg["id"], pending_rooms(hass, m.entry.options))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "climate_control/add_rooms", vol.Required("rooms"): [{vol.Required("name"): str, vol.Required("climates"): [str]}]})
@callback
def ws_add_rooms(hass, connection, msg):
    m = _manager(hass)
    if m is None:
        connection.send_error(msg["id"], "not_loaded", "Climate Control is not set up")
        return
    options = dict(m.entry.options)
    rooms = list(options.get(CONF_ROOMS, []))
    taken = {slugify(r[CONF_ROOM_NAME]) for r in rooms}
    used = set(used_climates(options))
    added = []
    for r in msg["rooms"]:
        climates = [c for c in r["climates"] if c not in used and c.startswith("climate.")]
        if not climates:
            continue
        name = unique_name(r["name"].strip() or climates[0], taken)
        taken.add(slugify(name))
        used.update(climates)
        rooms.append({CONF_ROOM_NAME: name, CONF_CLIMATES: climates})
        added.append(name)
    if added:
        hass.config_entries.async_update_entry(m.entry, options={**options, CONF_ROOMS: rooms})
    connection.send_result(msg["id"], {"added": added})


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
