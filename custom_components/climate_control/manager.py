"""Runtime logic: room schedules, boiler call, away mode and guards."""
from __future__ import annotations

import asyncio
import logging
import math
from functools import partial
from datetime import timedelta

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from . import cost
from .const import *
from .schedule import DAYS, active_temp, clean_steps

_LOGGER = logging.getLogger(__name__)
BAD = (STATE_UNAVAILABLE, STATE_UNKNOWN, None)


class Manager:
    def __init__(self, hass: HomeAssistant, entry) -> None:
        self.hass, self.entry = hass, entry
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.data: dict = {"away": False, "rooms": {}, "pre_away": {}}
        self._boiler_task: asyncio.Task | None = None
        self._guards: dict[str, callable] = {}
        self._unsubs: list = []
        self._choices: dict = {}  # per air conditioner: (current choice, when it last changed)

    # ---- configuration -------------------------------------------------
    @property
    def opts(self):
        return self.entry.options

    @property
    def rooms(self) -> dict[str, dict]:
        out = {}
        for r in self.opts.get(CONF_ROOMS, []):
            climates = list(r.get(CONF_CLIMATES) or ([r[CONF_CLIMATE]] if r.get(CONF_CLIMATE) else []))
            out[slugify(r[CONF_ROOM_NAME])] = {"name": r[CONF_ROOM_NAME], "climates": climates, "climate": climates[0] if climates else None, "sensor": r.get(CONF_SENSOR), "ac": r.get(CONF_AC), "ac_power": r.get(CONF_AC_POWER)}
        return out

    @property
    def all_climates(self) -> list[str]:
        return [c for r in self.rooms.values() for c in r["climates"]]

    @property
    def frost(self) -> float:
        return float(self.opts.get(CONF_FROST, 7.0))

    @property
    def boiler(self) -> str:
        return self.opts[CONF_BOILER]

    @property
    def ac_mode(self) -> bool:
        return self.opts.get(CONF_MODE) == MODE_COMBI_AC

    @property
    def cooling_mode(self) -> bool:
        """House-wide: when on, nothing is heated and the air conditioners cool (cold air travels between rooms)."""
        return self.ac_mode and bool(self.data.get("cool_mode"))

    async def set_cooling_mode(self, on: bool) -> None:
        if on == bool(self.data.get("cool_mode")):
            return
        self.data["cool_mode"] = on
        self._save()
        for key in self.rooms:
            if self.room_state(key)["ha"]:
                await self.apply_room(key, force=True)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)
        self.evaluate_boiler()

    def _number(self, entity_id):
        st = self.hass.states.get(entity_id) if entity_id else None
        if st is None or st.state in BAD:
            return None
        try:  # a weather entity keeps its temperature in an attribute
            return float(st.attributes.get("temperature")) if entity_id.startswith("weather.") else float(st.state)
        except (ValueError, TypeError):
            return None

    def _watts(self, entity_id):
        """A power sensor in watts (kW sensors are converted); None when unavailable."""
        v = self._number(entity_id)
        if v is None:
            return None
        return v * 1000 if (self.hass.states.get(entity_id).attributes.get("unit_of_measurement") == "kW") else v

    def energy(self, ac: str | None = None) -> dict:
        """Current gas versus air conditioning costs (pence per kWh of heat) for one air conditioner (the first one by default)."""
        units = self.opts.get(CONF_AC_UNITS) or []
        ac = ac or (units[0] if units else "")
        prof = (self.opts.get(CONF_AC_PROFILES) or {}).get(ac, {})
        opts = {**self.opts}
        if prof.get(CONF_COP_TABLE):
            opts[CONF_COP_TABLE] = prof[CONF_COP_TABLE]
        draw = prof.get(CONF_AC_DRAW_W) or opts.get(CONF_AC_DRAW_W)
        outside = self._number(self.opts.get(CONF_OUTSIDE))
        band = self._draw_band(outside)
        learned = [v for key, r in self.rooms.items() if r["ac"] == ac and isinstance(d := self.data.get("ac_draw", {}).get(key), dict) and (v := d.get(band) or d.get("any"))]
        if learned:  # what this air conditioner really draws at this outside temperature (measured)
            draw = sum(learned) / len(learned)
        opts[CONF_AC_DRAW_W] = draw
        ac_w = sum(w for r in self.rooms.values() if (w := self._watts(r["ac_power"])) is not None)
        choice, since = self._choices.get(ac, (None, None))
        snap = cost.snapshot(opts, dt_util.now(), outside, self._number(self.opts.get(CONF_BATTERY_SOC)), choice, self._watts(self.opts.get(CONF_BATTERY_PSENSOR)), ac_w)
        new, now = snap["cheapest"], dt_util.utcnow()
        held = since is not None and (now - since).total_seconds() < float(self.opts.get(CONF_SWAP, SWAP_MINUTES)) * 60
        if choice is not None and new != choice and held and not snap["reason"]:
            new = snap["cheapest"] = choice  # too soon to swap again (missing data always falls back to gas at once)
        elif new != choice:
            since = None if snap["reason"] else now  # a fallback for missing data must not start the hold
        self._choices[ac] = (new, since)
        return snap

    def room_method(self, key: str):
        """None without an air conditioner; else 'ac', 'gas' or 'idle' (room switched off, away, or not following a schedule)."""
        ac = self.rooms[key]["ac"]
        if not self.ac_mode or not ac:
            return None
        rs = self.room_state(key)
        if self.data["away"] or not rs["enabled"] or not rs["ha"]:
            return "idle"
        st = self._usable(ac)
        if self.cooling_mode:
            return "cool" if st is not None and "cool" in st.attributes.get("hvac_modes", []) and self.scheduled_cool(key) is not None else "standby"
        if st is None:
            return "gas"
        wanted, lowest = self.scheduled_temp(key), st.attributes.get("min_temp")
        if wanted is not None and lowest is not None and wanted < float(lowest):
            return "gas"  # the unit cannot heat to a setpoint this low (for example a 10 degree setback)
        return "ac" if self.energy(ac)["cheapest"] == "ac" else "gas"

    def cool_steps(self, key: str) -> dict:
        return self.room_state(key).setdefault("cool_steps", clean_steps({}))

    def scheduled_cool(self, key: str):
        """Cooling target from the room's cooling schedule; None (a gap, or a step set to 0 = off) means the AC stays off."""
        t = active_temp(self.cool_steps(key), dt_util.now())
        return None if t is None or t <= 0 else t

    def energy_sources(self) -> list[str]:
        return [e for e in (self.opts.get(CONF_OUTSIDE), self.opts.get(CONF_BATTERY_SOC)) if e]

    def room_state(self, key: str) -> dict:
        return self.data["rooms"].setdefault(key, {"enabled": True, "ha": False, "steps": clean_steps({})})

    # ---- lifecycle -----------------------------------------------------
    async def async_start(self) -> None:
        saved = await self._store.async_load()
        if saved:
            self.data.update(saved)
        for key in self.rooms:
            self.room_state(key)
        climates = self.all_climates
        if climates:
            self._unsubs.append(async_track_state_change_event(self.hass, climates, self._climate_changed))
        sensors = [r["sensor"] for r in self.rooms.values() if r["sensor"]]
        if sensors:
            self._unsubs.append(async_track_state_change_event(self.hass, sensors, self._sensor_changed))
        if self.ac_mode and self.energy_sources():
            self._unsubs.append(async_track_state_change_event(self.hass, self.energy_sources(), self._energy_changed))
        self._ticks = 0
        self._unsubs.append(async_call_later(self.hass, 5, self._startup_apply))
        self._unsubs.append(async_track_time_interval(self.hass, self._tick, timedelta(minutes=1)))
        self.evaluate_boiler()

    async def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        for c in self._guards.values():
            c()
        if self._boiler_task:
            self._boiler_task.cancel()
        await self._store.async_save(self.data)  # a reload right after an edit must not lose the pending save

    def _save(self) -> None:
        self._store.async_delay_save(lambda: self.data, 2)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    # ---- helpers -------------------------------------------------------
    def scheduled_temp(self, key: str):
        return active_temp(self.room_state(key)["steps"], dt_util.now())

    async def _climate(self, service: str, entity: str, **data) -> None:
        await self.hass.services.async_call("climate", service, {"entity_id": entity, **data}, blocking=True)

    def _usable(self, entity: str):
        st = self.hass.states.get(entity)
        return None if st is None or st.state in BAD else st

    # ---- room schedule -------------------------------------------------
    async def apply_room(self, key: str, force: bool = False) -> None:
        if self.data["away"] or key not in self.rooms:
            return
        rs = self.room_state(key)
        method = self.room_method(key)
        shut = self.cooling_mode and self.room_state(key)["enabled"] and self.room_state(key)["ha"]
        for ent in self.rooms[key]["climates"]:
            if method in ("ac", "cool") or shut:
                await self._hold_frost(ent)  # the air conditioner heats this room, so the valves stay shut
            else:
                await self._apply_one(key, ent, rs, force)
        await self._apply_ac(key, method, force)
        self._remember_method(key, method)

    def _remember_method(self, key: str, method) -> None:
        methods = self.data.setdefault("methods", {})
        if methods.get(key) != method:
            methods[key] = method
            self._store.async_delay_save(lambda: self.data, 2)

    async def _apply_ac(self, key: str, method, force: bool) -> None:
        ac = self.rooms[key]["ac"]
        st = self._usable(ac) if ac else None
        if st is None:
            return
        modes = st.attributes.get("hvac_modes", [])
        if method == "cool":
            if st.state != "cool":
                await self._climate("set_hvac_mode", ac, hvac_mode="cool")
            target = max(float(st.attributes.get("min_temp", 0) or 0), self.scheduled_cool(key))
            if st.attributes.get("temperature") != target:
                await self._climate("set_temperature", ac, temperature=target)
        elif method == "standby":
            if st.state != "off" and "off" in modes:
                await self._climate("set_hvac_mode", ac, hvac_mode="off")
        elif method == "ac":
            if "heat" in modes and st.state != "heat":
                await self._climate("set_hvac_mode", ac, hvac_mode="heat")
            temp = self.scheduled_temp(key)
            if temp is not None:
                target = max(float(st.attributes.get("min_temp", 0) or 0), temp)
                if st.attributes.get("temperature") != target:
                    await self._climate("set_temperature", ac, temperature=target)
        elif st.state != "off" and "off" in modes and (method == "gas" or self.data.get("methods", {}).get(key) in ("ac", "cool") or (force and not self.room_state(key)["enabled"])):
            await self._climate("set_hvac_mode", ac, hvac_mode="off")

    @callback
    def _energy_changed(self, _event) -> None:
        self.hass.async_create_background_task(self._reapply_ac(), "climate_control_reapply_ac")

    async def _reapply_ac(self) -> None:
        for key, r in self.rooms.items():
            if (r["ac"] or self.cooling_mode) and self.room_state(key)["ha"]:
                await self.apply_room(key)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)
        self.evaluate_boiler()

    async def _apply_one(self, key: str, ent: str, rs: dict, force: bool) -> None:
        st = self._usable(ent)
        if st is None:
            return
        modes = st.attributes.get("hvac_modes", [])
        if not rs["enabled"]:
            if force and st.state != "off" and "off" in modes:
                await self._climate("set_hvac_mode", ent, hvac_mode="off")
        elif rs["ha"]:
            if "heat" in modes and st.state != "heat":
                await self._climate("set_hvac_mode", ent, hvac_mode="heat")
            temp = self.scheduled_temp(key)
            if temp is not None and st.attributes.get("temperature") != temp:
                await self._climate("set_temperature", ent, temperature=temp)
        elif force:
            mode = "auto" if "auto" in modes else "heat"
            if st.state != mode and mode in modes:
                await self._climate("set_hvac_mode", ent, hvac_mode=mode)

    async def set_flag(self, key: str, flag: str, value: bool) -> None:
        if self.data["away"] and flag == "enabled" and value:
            return  # guard: cannot enable rooms in away mode
        if self.data["away"] and flag == "ha":
            self.room_state(key)[flag] = value
            self._save()
            return
        self.room_state(key)[flag] = value
        self._save()
        await self.apply_room(key, force=True)
        self.evaluate_boiler()

    async def set_steps(self, key: str, steps: dict, kind: str = "heat") -> None:
        clean = clean_steps(steps)
        if kind == "cool":
            for day in clean.values():
                for s in day:
                    if s["temp"] != 0 and not 16 <= s["temp"] <= 30:
                        raise ValueError("A cooling step must be Off (0) or between 16 and 30 °C")
        self.room_state(key)["cool_steps" if kind == "cool" else "steps"] = clean
        self._save()
        await self.apply_room(key)

    async def _startup_apply(self, _now) -> None:
        """After a start or reload, bring rooms in line at once instead of waiting for the next minute."""
        for key in self.rooms:
            if self.room_state(key)["ha"]:
                await self.apply_room(key)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)
        self.evaluate_boiler()

    @staticmethod
    def _draw_band(outside) -> str:
        """Outside temperature in 5 degree steps ('5' means 5 to 10 C); 'any' when unknown."""
        return "any" if outside is None else str(int(math.floor(outside / 5.0) * 5))

    def _learn_draw(self) -> None:
        """Remember each air conditioner's real electrical draw while it runs (from its power sensor), per outside temperature band."""
        learned = self.data.setdefault("ac_draw", {})
        band = self._draw_band(self._number(self.opts.get(CONF_OUTSIDE)))
        for key, r in self.rooms.items():
            watts, st = self._watts(r["ac_power"]), self._usable(r["ac"]) if r["ac"] else None
            if watts is None or st is None or st.attributes.get("hvac_action") not in ("heating", "cooling") or watts < 150:
                continue
            d = learned.get(key)
            if not isinstance(d, dict):
                d = learned[key] = {"any": d} if d else {}
            changed = False
            for b in {band, "any"}:
                old = d.get(b)
                new = watts if old is None else 0.8 * old + 0.2 * watts
                changed = changed or old is None or abs(new - old) > 50
                d[b] = round(new) if old is None or abs(new - old) > 50 else new
            if changed:
                self._store.async_delay_save(lambda: self.data, 2)

    async def _tick(self, _now) -> None:
        self._learn_draw()
        self._ticks += 1
        await self._push_external(refresh=self._ticks % 10 == 0)
        for key in self.rooms:
            if self.room_state(key)["ha"]:
                await self.apply_room(key)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)
        self.evaluate_boiler()

    # ---- away mode -----------------------------------------------------
    async def set_away(self, on: bool) -> None:
        if on == self.data["away"]:
            return
        if on:
            self.data["pre_away"] = {
                "enabled": {k: self.room_state(k)["enabled"] for k in self.rooms},
                "targets": {c: (self._usable(c) or _Dummy).attributes.get("temperature") for r in self.rooms.values() for c in r["climates"]},
            }
            self.data["away"] = True
            for key, r in self.rooms.items():
                self.room_state(key)["enabled"] = False
                for c in r["climates"]:
                    await self._hold_frost(c)
                await self._ac_off(key)
        else:
            self.data["away"] = False
            pre = self.data.get("pre_away", {})
            for key in self.rooms:
                self.room_state(key)["enabled"] = pre.get("enabled", {}).get(key, True)
            for key, r in self.rooms.items():
                rs = self.room_state(key)
                for c in r["climates"]:
                    target = pre.get("targets", {}).get(c)
                    if not rs["ha"] and rs["enabled"] and target is not None and self._usable(c):
                        await self._climate("set_temperature", c, temperature=target)
                await self.apply_room(key, force=True)
        self._save()
        self.evaluate_boiler()

    def _frost_target(self, st) -> float:
        return max(float(st.attributes.get("min_temp", 0) or 0), self.frost)

    async def _hold_frost(self, entity: str) -> None:
        st = self._usable(entity)
        if st is None:
            return
        if st.state != "heat" and "heat" in st.attributes.get("hvac_modes", []):
            await self._climate("set_hvac_mode", entity, hvac_mode="heat")
        want = self._frost_target(st)
        if st.attributes.get("temperature") != want:
            await self._climate("set_temperature", entity, temperature=want)

    async def _ac_off(self, key: str) -> None:
        ac = self.rooms[key]["ac"]
        st = self._usable(ac) if ac else None
        if st is not None and st.state != "off" and "off" in st.attributes.get("hvac_modes", []):
            await self._climate("set_hvac_mode", ac, hvac_mode="off")
        self._remember_method(key, "idle")

    # ---- guards --------------------------------------------------------
    @callback
    def _climate_changed(self, event) -> None:
        entity = event.data["entity_id"]
        self.evaluate_boiler()
        new, old = event.data.get("new_state"), event.data.get("old_state")
        if not self.data["away"] or new is None or old is None:
            return
        if new.attributes.get("temperature") == old.attributes.get("temperature"):
            return
        if entity in self._guards:
            self._guards.pop(entity)()
        self._guards[entity] = async_call_later(self.hass, GUARD_SECONDS, partial(self._guard_due, entity))

    async def _guard_due(self, entity: str, _now) -> None:
        await self._guard(entity)

    async def _guard(self, entity: str) -> None:
        self._guards.pop(entity, None)
        st = self._usable(entity)
        if not self.data["away"] or st is None:
            return
        cur, want = st.attributes.get("temperature"), self._frost_target(st)
        if isinstance(cur, (int, float)) and abs(cur - want) > 0.1:
            await self._climate("set_temperature", entity, temperature=want)

    # ---- room temperature source for valves -----------------------------
    def _external_entities(self, climate: str):
        reg = er.async_get(self.hass)
        ent = reg.async_get(climate)
        sw = num = None
        if ent and ent.device_id:
            for e in er.async_entries_for_device(reg, ent.device_id):
                if e.domain == "switch" and e.entity_id.endswith("external_temperature_sensor"):
                    sw = e.entity_id
                elif e.domain == "number" and "external_temperature_sensor_value" in e.entity_id:
                    num = e.entity_id
        return sw, num

    @callback
    def _sensor_changed(self, _event) -> None:
        self.hass.async_create_background_task(self._push_external(), "climate_control_push_external")

    async def _push_external(self, refresh: bool = False) -> None:
        """Feed a room's temperature sensor to valves that accept an external reading."""
        for r in self.rooms.values():
            if not r["sensor"]:
                continue
            src = self._usable(r["sensor"])
            try:
                val = round(float(src.state), 1) if src else None
            except ValueError:
                val = None
            for c in r["climates"]:
                sw, num = self._external_entities(c)
                if not sw or not num:
                    continue
                sw_state = self.hass.states.get(sw)
                if val is None:
                    if sw_state and sw_state.state == "on":
                        await self.hass.services.async_call("switch", "turn_off", {"entity_id": sw})
                    continue
                if sw_state and sw_state.state == "off":
                    await self.hass.services.async_call("switch", "turn_on", {"entity_id": sw})
                cur = self._usable(num)
                try:
                    cur_v = float(cur.state) if cur else None
                except ValueError:
                    cur_v = None
                if refresh or cur_v is None or abs(cur_v - val) > 0.05:
                    await self.hass.services.async_call("number", "set_value", {"entity_id": num, "value": val})

    # ---- boiler --------------------------------------------------------
    def demand(self) -> bool:
        boiler_on = (self.hass.states.get(self.boiler) or _Dummy).state == "on"
        for c in self.all_climates:
            st = self._usable(c)
            if st is None:
                continue
            if self.data["away"]:
                t = st.attributes.get("current_temperature")
                if isinstance(t, (int, float)) and t < self.frost + (1 if boiler_on else 0):
                    return True
            elif st.attributes.get("hvac_action") == "heating":
                return True
        return False

    @callback
    def evaluate_boiler(self) -> None:
        if self._boiler_task and not self._boiler_task.done():
            self._boiler_task.cancel()
        # a background task: the boiler waits (off delay, minimum on time) can last minutes and must not hold up Home Assistant starting
        self._boiler_task = self.hass.async_create_background_task(self._boiler_run(), "climate_control_boiler")

    def _remaining(self, minutes_key: str) -> float:
        st = self.hass.states.get(self.boiler)
        if st is None:
            return 0
        age = (dt_util.utcnow() - st.last_changed).total_seconds()
        return max(0.0, float(self.opts.get(minutes_key, 0)) * 60 - age)

    async def _boiler_run(self) -> None:
        try:
            st = self.hass.states.get(self.boiler)
            if st is None or st.state in BAD:
                return
            if self.demand():
                if st.state != "off":
                    return
                await asyncio.sleep(self._remaining(CONF_MIN_OFF))
                if self.demand():
                    await self.hass.services.async_call("switch", "turn_on", {"entity_id": self.boiler})
            else:
                if st.state != "on":
                    return
                await asyncio.sleep(float(self.opts.get(CONF_OFF_DELAY, 0)) * 60)
                if self.demand():
                    return
                await asyncio.sleep(self._remaining(CONF_MIN_ON))
                if not self.demand():
                    await self.hass.services.async_call("switch", "turn_off", {"entity_id": self.boiler})
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Boiler control failed")


class _Dummy:
    state = None
    attributes: dict = {}
