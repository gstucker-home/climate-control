"""Config flow: boiler settings, then add/remove rooms from the options menu."""
from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector as sel
from homeassistant.util import slugify

from .const import *
from .helpers import default_name as _default_name, pending_rooms, room_climates as _climates, unique_name as _unique_name, used_climates


class ClimateControlFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input is not None:
            return self.async_create_entry(title="Climate Control", data={}, options={**DEFAULTS, **user_input, CONF_ROOMS: []})
        return self.async_show_form(step_id="user", data_schema=_settings_schema({}))

    @staticmethod
    def async_get_options_flow(entry):
        return OptionsFlow()


def _settings_schema(o):
    return vol.Schema({
        vol.Required(CONF_BOILER, default=o.get(CONF_BOILER, vol.UNDEFINED)): sel.EntitySelector(sel.EntitySelectorConfig(domain="switch")),
        vol.Required(CONF_FROST, default=o.get(CONF_FROST, 7.0)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=15, step=0.5, unit_of_measurement="°C")),
        vol.Required(CONF_MIN_ON, default=o.get(CONF_MIN_ON, 3)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="min")),
        vol.Required(CONF_MIN_OFF, default=o.get(CONF_MIN_OFF, 1)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="min")),
        vol.Required(CONF_OFF_DELAY, default=o.get(CONF_OFF_DELAY, 1)): sel.NumberSelector(sel.NumberSelectorConfig(min=0, max=30, step=1, unit_of_measurement="min")),
    })


class OptionsFlow(config_entries.OptionsFlow):
    def _used(self, skip: str | None = None) -> list[str]:
        return used_climates(self.config_entry.options, skip)

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["add_all", "add_room", "edit_room", "remove_room", "settings"])

    async def async_step_settings(self, user_input=None):
        o = dict(self.config_entry.options)
        if user_input is not None:
            return self.async_create_entry(data={**o, **user_input})
        return self.async_show_form(step_id="settings", data_schema=_settings_schema(o))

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
            return self.async_create_entry(data={**o, CONF_ROOMS: [new if r is cur else r for r in rooms]})
        sensor_key = vol.Optional(CONF_SENSOR, description={"suggested_value": cur.get(CONF_SENSOR)}) if cur.get(CONF_SENSOR) else vol.Optional(CONF_SENSOR)
        return self.async_show_form(step_id="edit_room_details", data_schema=vol.Schema({
            vol.Required(CONF_CLIMATES, default=_climates(cur)): sel.EntitySelector(sel.EntitySelectorConfig(domain="climate", multiple=True, exclude_entities=self._used(skip=self._editing))),
            sensor_key: sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="temperature")),
        }), description_placeholders={"room": self._editing})

    async def async_step_remove_room(self, user_input=None):
        o = dict(self.config_entry.options)
        rooms = o.get(CONF_ROOMS, [])
        if user_input is not None:
            keep = [r for r in rooms if r[CONF_ROOM_NAME] not in user_input["remove"]]
            return self.async_create_entry(data={**o, CONF_ROOMS: keep})
        return self.async_show_form(step_id="remove_room", data_schema=vol.Schema({
            vol.Required("remove", default=[]): sel.SelectSelector(sel.SelectSelectorConfig(options=[r[CONF_ROOM_NAME] for r in rooms], multiple=True)),
        }))
