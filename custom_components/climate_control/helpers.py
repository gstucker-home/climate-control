"""Shared room helpers: area lookup, naming and grouping of new thermostats."""
from __future__ import annotations

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.util import slugify

from .const import CONF_AC_UNITS, CONF_CLIMATE, CONF_CLIMATES, CONF_ROOM_NAME, CONF_ROOMS


def area_id(hass, entity_id: str):
    ent = er.async_get(hass).async_get(entity_id)
    found = ent.area_id if ent else None
    if not found and ent and ent.device_id:
        dev = dr.async_get(hass).async_get(ent.device_id)
        found = dev.area_id if dev else None
    return found


def default_name(hass, entity_id: str) -> str:
    """Name a room after the thermostat's Home Assistant area, else its own name."""
    found = area_id(hass, entity_id)
    if found:
        area = ar.async_get(hass).async_get_area(found)
        if area:
            return area.name
    st = hass.states.get(entity_id)
    return (st.attributes.get("friendly_name") if st else None) or entity_id


def unique_name(name: str, taken: set[str]) -> str:
    base, n = name, 2
    while slugify(name) in taken:
        name = f"{base} {n}"
        n += 1
    return name


def room_climates(room: dict) -> list[str]:
    return list(room.get(CONF_CLIMATES) or ([room[CONF_CLIMATE]] if room.get(CONF_CLIMATE) else []))


def used_climates(options, skip: str | None = None) -> list[str]:
    """Entities that cannot be chosen as a room thermostat: those already in another room, and air conditioner units."""
    return [c for r in options.get(CONF_ROOMS, []) if r[CONF_ROOM_NAME] != skip for c in room_climates(r)] + list(options.get(CONF_AC_UNITS) or [])


def pending_rooms(hass, options) -> list[dict]:
    """Thermostats that are not in a room yet, grouped by Home Assistant area."""
    rooms = options.get(CONF_ROOMS, [])
    used = set(used_climates(options))
    new = sorted(e for e in hass.states.async_entity_ids("climate") if e not in used)
    groups: dict = {}
    for e in new:
        groups.setdefault(area_id(hass, e) or e, []).append(e)
    taken = {slugify(r[CONF_ROOM_NAME]) for r in rooms}
    out = []
    for members in groups.values():
        name = unique_name(default_name(hass, members[0]), taken)
        taken.add(slugify(name))
        out.append({CONF_ROOM_NAME: name, CONF_CLIMATES: members})
    return out
