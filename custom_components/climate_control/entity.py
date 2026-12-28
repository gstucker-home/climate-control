"""Shared entity base."""
from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL_UPDATE


class CCEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager, key: str | None) -> None:
        self.manager, self.key = manager, key
        eid = manager.entry.entry_id
        if key:
            self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"{eid}_{key}")}, name=f"{manager.rooms[key]['name']} (Climate Control)")
        else:
            self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, eid)}, name="Climate Control")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self.async_write_ha_state))
