"""Shared helpers: rooms are Home Assistant areas, found from where each thermostat is."""
from __future__ import annotations

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.util import slugify

from .const import (CONF_AC, CONF_AC_AREAS, CONF_AC_POWER, CONF_BOILER_CALL, CONF_AC_PROFILES, CONF_AC_UNITS, CONF_AREA_KEYS, CONF_CLIMATE, CONF_CLIMATES, CONF_RAD_WATTS,
                    CONF_ROOM_NAME, CONF_ROOMS, CONF_SENSOR, CONF_SENSOR_OFFSET, CONF_THERMOSTATS, DOMAIN)


def area_id(hass, entity_id: str):
    """The area an entity is in: its own, else its device's."""
    ent = er.async_get(hass).async_get(entity_id)
    found = ent.area_id if ent else None
    if not found and ent and ent.device_id:
        dev = dr.async_get(hass).async_get(ent.device_id)
        found = dev.area_id if dev else None
    return found


def thermostats(hass, options) -> list[str]:
    """Every radiator thermostat: climate entities that are enabled and are not air conditioners or Climate Control's own."""
    skip = set(options.get(CONF_AC_UNITS) or [])
    return sorted(e.entity_id for e in er.async_get(hass).entities.values()
                  if e.domain == "climate" and e.platform != DOMAIN and not e.disabled_by and e.entity_id not in skip)


def without_area(hass, options) -> list[str]:
    return [e for e in thermostats(hass, options) if not area_id(hass, e)]


def sensor_offset(hass, tset: dict, climates: list, sensor) -> float:
    """The correction for a room's sensor: the one set on the thermostat that is the sensor's own device (a room stat's own row), else the one on the row that chose the sensor."""
    if not sensor:
        return 0.0
    reg = er.async_get(hass)
    sens = reg.async_get(sensor)
    if sens is not None and sens.device_id:
        for c in climates:
            ent = reg.async_get(c)
            if ent is not None and ent.device_id == sens.device_id and (tset.get(c) or {}).get(CONF_SENSOR_OFFSET):
                return float(tset[c][CONF_SENSOR_OFFSET])
    return next((float(t.get(CONF_SENSOR_OFFSET) or 0) for c in climates if (t := tset.get(c) or {}).get(CONF_SENSOR)), 0.0)


def build_rooms(hass, options) -> dict[str, dict]:
    """One room per area that has at least one thermostat in it."""
    keys, tset, ac_areas = options.get(CONF_AREA_KEYS) or {}, options.get(CONF_THERMOSTATS) or {}, options.get(CONF_AC_AREAS) or {}
    profiles, units, areas = options.get(CONF_AC_PROFILES) or {}, list(options.get(CONF_AC_UNITS) or []), ar.async_get(hass)
    by_area: dict[str, list[str]] = {}
    for e in thermostats(hass, options):
        if a := area_id(hass, e):
            by_area.setdefault(a, []).append(e)
    out = {}
    for a, climates in by_area.items():
        area = areas.async_get_area(a)
        if area is None:
            continue
        key = keys.get(a) or a
        sensor = next((t[CONF_SENSOR] for c in climates if (t := tset.get(c) or {}).get(CONF_SENSOR)), None)
        offset = sensor_offset(hass, tset, climates, sensor)
        watts = sum(float(t[CONF_RAD_WATTS]) for c in climates if (t := tset.get(c) or {}).get(CONF_RAD_WATTS)) or None
        ac = next((u for u in units if area_id(hass, u) == a), None) or ac_areas.get(a)
        out[key] = {"name": area.name, "area_id": a, "climates": climates, "climate": climates[0], "sensor": sensor, "sensor_offset": offset, "ac": ac,
                    "ac_power": (profiles.get(ac) or {}).get(CONF_AC_POWER) if ac else None, "rad_watts": watts,
                    "boiler_call": any((tset.get(c) or {}).get(CONF_BOILER_CALL, True) for c in climates)}
    return out


def set_thermostat_area(hass, entity_id: str, area: str) -> None:
    """Put a thermostat in an area: its device when it has one (so its other entities follow), else the entity."""
    ents, devs = er.async_get(hass), dr.async_get(hass)
    ent = ents.async_get(entity_id)
    if ent is None:
        return
    if ent.device_id and ent.area_id is None:
        devs.async_update_device(ent.device_id, area_id=area)
    else:
        ents.async_update_entity(entity_id, area_id=area)


def migrate_options(hass, entry) -> dict | None:
    """Turn the old list of invented rooms into areas. Returns new options, or None when there is nothing to migrate."""
    o = dict(entry.options)
    if CONF_ROOMS not in o:
        return None
    devs, ents = dr.async_get(hass), er.async_get(hass)
    keys, tset, ac_areas, profiles = dict(o.get(CONF_AREA_KEYS) or {}), dict(o.get(CONF_THERMOSTATS) or {}), dict(o.get(CONF_AC_AREAS) or {}), {k: dict(v) for k, v in (o.get(CONF_AC_PROFILES) or {}).items()}
    for r in o.get(CONF_ROOMS) or []:
        key = slugify(r[CONF_ROOM_NAME])
        climates = list(r.get(CONF_CLIMATES) or ([r[CONF_CLIMATE]] if r.get(CONF_CLIMATE) else []))
        area = next((a for c in climates if (a := area_id(hass, c))), None)
        if area is None and (dev := devs.async_get_device(identifiers={(DOMAIN, f"{entry.entry_id}_{key}")})):
            area = dev.area_id  # the room's own device was in an area even though its thermostat was not
        if area is None:
            continue  # the thermostat needs an area in Home Assistant; its stored data stays under this key
        keys[area] = keys.get(area) or key
        for c in climates:
            if not area_id(hass, c):
                set_thermostat_area(hass, c, area)
        if r.get(CONF_RAD_WATTS) and climates:
            for c in climates:
                tset.setdefault(c, {}).setdefault(CONF_RAD_WATTS, round(float(r[CONF_RAD_WATTS]) / len(climates)))
        if r.get(CONF_SENSOR) and climates:
            tset.setdefault(climates[0], {}).setdefault(CONF_SENSOR, r[CONF_SENSOR])
        if r.get(CONF_AC):
            ac_areas.setdefault(area, r[CONF_AC])
            if r.get(CONF_AC_POWER):
                profiles.setdefault(r[CONF_AC], {}).setdefault(CONF_AC_POWER, r[CONF_AC_POWER])
    o.pop(CONF_ROOMS)
    o.update({CONF_AREA_KEYS: keys, CONF_THERMOSTATS: tset, CONF_AC_AREAS: ac_areas, CONF_AC_PROFILES: profiles})
    return o
