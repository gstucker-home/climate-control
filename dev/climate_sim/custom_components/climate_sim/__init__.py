"""Test rig: simulated air conditioners and a simulated radiator valve. Not part of Climate Control."""
from __future__ import annotations

from homeassistant.helpers.dispatcher import async_dispatcher_send

DOMAIN = "climate_sim"
SIGNAL = f"{DOMAIN}_update"
PLATFORMS = ["climate", "number", "sensor", "binary_sensor"]

# Two rooms, each with an air conditioner; the lounge also has a simulated radiator valve.
ROOMS = {"lounge": "Lounge", "main_bedroom": "Main Bedroom"}


class Rig:
    def __init__(self, hass):
        self.hass = hass
        self.outside = 8.0
        self.room = {"lounge": 17.5, "main_bedroom": 16.5}
        self.units: dict[str, dict] = {}

    def signal(self):
        async_dispatcher_send(self.hass, SIGNAL)


async def async_setup_entry(hass, entry):
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = Rig(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return ok
