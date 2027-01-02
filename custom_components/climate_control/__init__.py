"""Climate Control: room schedules, away mode and boiler call logic."""
from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from . import websocket_api
from .const import DOMAIN
from .helpers import migrate_options
from .manager import Manager

PANEL_URL = "climate-control"
STATIC = "/climate_control_static"
PLATFORMS = ["switch", "sensor", "binary_sensor", "select"]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    websocket_api.async_register(hass)
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC, str(Path(__file__).parent / "frontend"), False)])
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if (migrated := migrate_options(hass, entry)) is not None:  # 2.1.0: rooms are now Home Assistant areas
        hass.config_entries.async_update_entry(entry, options=migrated)
    old = {"min_on_minutes": "min_on_seconds", "min_off_minutes": "min_off_seconds", "off_delay_minutes": "off_delay_seconds"}
    if any(k in entry.options for k in old):  # 3.2.0: the boiler delays are in seconds, not minutes
        o = {k: v for k, v in entry.options.items() if k not in old}
        for k, n in old.items():
            if k in entry.options:
                o[n] = round(float(entry.options[k]) * 60)
        hass.config_entries.async_update_entry(entry, options=o)
    manager = Manager(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = manager
    await manager.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Remove devices left behind by rooms that no longer exist.
    reg = dr.async_get(hass)
    valid = {(DOMAIN, entry.entry_id)} | {(DOMAIN, f"{entry.entry_id}_{k}") for k in manager.rooms}
    for dev in dr.async_entries_for_config_entry(reg, entry.entry_id):
        if not (dev.identifiers & valid):
            reg.async_remove_device(dev.id)
    if PANEL_URL not in hass.data.get("frontend_panels", {}):
        await panel_custom.async_register_panel(
            hass, webcomponent_name="climate-control-panel", frontend_url_path=PANEL_URL,
            module_url=f"{STATIC}/climate-control-panel.js?v=101", sidebar_title="Climate Control",
            sidebar_icon="mdi:home-thermometer", require_admin=False,
        )
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        await hass.data[DOMAIN].pop(entry.entry_id).async_stop()
        frontend.async_remove_panel(hass, PANEL_URL)
    return ok
