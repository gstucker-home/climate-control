"""Shared entity base."""
from __future__ import annotations

from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.util import slugify

from .const import DOMAIN, SIGNAL_UPDATE


def _thermostat_area(hass, room) -> str | None:
    """Name of the Home Assistant area the room's thermostat is in, to pre-fill the new device's area."""
    ents, devs, areas = er.async_get(hass), dr.async_get(hass), ar.async_get(hass)
    for cid in room.get("climates") or []:
        ent = ents.async_get(cid)
        area_id = ent.area_id if ent else None
        if not area_id and ent and ent.device_id and (dev := devs.async_get(ent.device_id)):
            area_id = dev.area_id
        if area_id and (area := areas.async_get_area(area_id)):
            return area.name
    return None


class CCEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager, key: str | None) -> None:
        self.manager, self.key = manager, key
        eid = manager.entry.entry_id
        if key:
            room = manager.rooms[key]
            area = _thermostat_area(manager.hass, room)
            # Home Assistant puts the area name in new entity ids, so when the room is named after its area the
            # device is just "Climate Control" and the room name is not repeated.
            same = bool(area) and slugify(area) == slugify(room["name"])
            self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"{eid}_{key}")}, name="Climate Control" if same else f"{room['name']} (Climate Control)", suggested_area=area)
        else:
            self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, eid)}, name="Climate Control")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self.async_write_ha_state))
