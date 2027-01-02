"""Runtime logic: room schedules, boiler call, away mode and guards."""
from __future__ import annotations

import asyncio
import logging
import math
import time
from functools import partial
from datetime import timedelta

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util, slugify

from . import cost, energy, usage
from .const import *
from .helpers import area_id, build_rooms
from .schedule import DAYS, active_temp, clean_steps, next_change

_LOGGER = logging.getLogger(__name__)
BAD = (STATE_UNAVAILABLE, STATE_UNKNOWN, None)


class Manager:
    def __init__(self, hass: HomeAssistant, entry) -> None:
        self.hass, self.entry = hass, entry
        self._store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.data: dict = {"away": False, "rooms": {}, "pre_away": {}}
        self._boiler_task: asyncio.Task | None = None
        self._guards: dict[str, callable] = {}
        self._boiler_want = None
        self._rooms: dict | None = None
        self._reg_timer = None
        self._call_on = False  # the boiler call: Climate Control's own decision (after the minimum on/off times and off delay), which the boiler switch then follows
        self._calling: set = set()  # thermostats currently counted as calling for heat (for the start and stop gap)
        self._unsubs: list = []
        self._ctx = Context()  # every command Climate Control sends carries this, so its own changes are not mistaken for manual ones
        self._last_cmd: dict = {}
        self._manual: dict = {}
        self._adopting: set = set()
        self._own: dict = {}  # timers that end a manual change on a thermostat running its own programme
        self._choices: dict = {}  # per air conditioner: (current choice, when it last changed)
        self._dem_ent: dict = {}  # per thermostat: the heating-demand percentage sensor of its device, or None
        self._lead: dict = {}  # per room led by its room sensor: True while the sensor says the room is below target (the room wants heat)

    # ---- configuration -------------------------------------------------
    @property
    def opts(self):
        return self.entry.options

    @property
    def rooms(self) -> dict[str, dict]:
        """The rooms: one per Home Assistant area that has a thermostat. Rebuilt when areas, devices or entities change."""
        if self._rooms is None:
            self._rooms = build_rooms(self.hass, self.opts)
        return self._rooms

    @callback
    def _registry_changed(self, _event) -> None:
        if self._reg_timer is None:
            self._reg_timer = async_call_later(self.hass, 3, self._registry_settled)

    @callback
    def _registry_settled(self, _now) -> None:
        self._reg_timer = None
        old = self._rooms or {}
        self._rooms = None
        self._dem_ent = {}
        new = self.rooms
        if {k: v["climates"] for k, v in old.items()} != {k: v["climates"] for k, v in new.items()} or any(old[k]["ac"] != new[k]["ac"] for k in old if k in new):
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)  # a room appeared or went away: entities and devices follow
        else:
            async_dispatcher_send(self.hass, SIGNAL_UPDATE)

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
        self.data["holds"] = {}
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
        prov = energy.provider(self)  # Energy Advisor when it is answering, else the settings typed here
        opts[CONF_GAS_PRICE] = prov.gas_price()
        now_local = dt_util.now()
        snap = cost.snapshot(opts, now_local, outside, self._number(self.opts.get(CONF_BATTERY_SOC)), choice, self._watts(self.opts.get(CONF_BATTERY_PSENSOR)), ac_w, prov.electric(now_local, ac_w, draw))
        snap["source"] = prov.source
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
            return "cool" if st is not None and "cool" in st.attributes.get("hvac_modes", []) and self.cool_target(key) is not None else "standby"
        if st is None:
            return "gas"
        source = self.source(key)
        if source == "gas":
            return "gas"  # the user chose gas for this room
        if source == "ac" and "heat" in st.attributes.get("hvac_modes", []):
            return "ac"  # the user chose the air conditioner, even if it costs more
        wanted, lowest = self.target_temp(key), st.attributes.get("min_temp")
        if wanted is not None and lowest is not None and wanted < float(lowest):
            return "gas"  # the unit cannot heat to a setpoint this low (for example a 10 degree setback)
        return "ac" if self.energy(ac)["cheapest"] == "ac" else "gas"

    # ---- manual holds, boost and heating source -----------------------------
    def hold(self, key: str):
        """The active manual hold of a room ({temp, until, mode}), or None."""
        h = self.data.get("holds", {}).get(key)
        b = self.data.get("boosts", {}).get(key)
        if not h and b and not self.cooling_mode and (dt_util.parse_datetime(b["until"]) or dt_util.utcnow()) > dt_util.utcnow():
            return {"temp": max(b["temps"].values()), "until": b["until"], "mode": "heat"}
        if not h:
            return None
        until = dt_util.parse_datetime(h["until"])
        if until is None or until <= dt_util.utcnow() or h.get("mode") != ("cool" if self.cooling_mode else "heat"):
            return None
        return h

    def target_temp(self, key: str):
        """What heating aims for: the manual hold if there is one, else the schedule."""
        h = self.hold(key)
        return h["temp"] if h and not self.cooling_mode else self.scheduled_temp(key)

    def cool_target(self, key: str):
        h = self.hold(key)
        return h["temp"] if h and self.cooling_mode else self.scheduled_cool(key)

    # per-thermostat holds: in a room with several thermostats, a manual change on one only holds that one
    def thold(self, ent: str):
        """The active manual hold of one thermostat ({temp, until, mode, ...}), or None."""
        h = self.data.get("tholds", {}).get(ent)
        if not h or self.cooling_mode or h.get("mode") != "heat":
            return None
        until = dt_util.parse_datetime(h["until"])
        return h if until is not None and until > dt_util.utcnow() else None

    def ent_target(self, key: str, ent: str):
        """What one thermostat aims for: its own hold if it has one, else the room's hold or schedule (a room led by its sensor has one target)."""
        h = None if self.room_led(key) else self.thold(ent)
        return h["temp"] if h else self.target_temp(key)

    # ---- rooms led by their room sensor ---------------------------------------
    def _room_reading(self, key: str):
        """The room sensor's temperature, or None when it is missing, unavailable or has been silent for over two hours."""
        sensor = self.rooms[key]["sensor"] if key in self.rooms else None
        st = self._usable(sensor) if sensor else None
        if st is None:
            return None
        seen = max(st.last_updated, getattr(st, "last_reported", None) or st.last_updated)
        if (dt_util.utcnow() - seen).total_seconds() > LEAD_STALE_SECONDS:
            return None
        try:
            return round(float(st.state) + self.rooms[key].get("sensor_offset", 0.0), 2)  # the correction set for this sensor
        except ValueError:
            return None

    def room_led(self, key: str) -> bool:
        """True when the room sensor is the authority: the room follows Climate Control's schedule (Use HA schedule on), heats by radiators and the sensor has a fresh reading.
        Then the sensor, not each valve, decides whether the room wants heat, and the valves are told what to do."""
        if key not in self.rooms or not self.rooms[key]["sensor"] or self.data["away"] or self.cooling_mode:
            return False
        rs = self.room_state(key)
        if not rs["enabled"] or not rs["ha"] or self.room_method(key) in ("ac", "cool"):
            return False
        return self._room_reading(key) is not None

    def room_wants_heat(self, key: str) -> bool:
        """The room's own heat call from its sensor: starts below target, stops at target (plus the stop gap)."""
        cur, tgt = self._room_reading(key), self.target_temp(key)
        if cur is None or tgt is None:
            self._lead.pop(key, None)
            return False
        start, stop = float(self.opts.get(CONF_HEAT_START_GAP, 0.0)), float(self.opts.get(CONF_HEAT_STOP_GAP, 0.0))
        below = round(tgt - cur, 2)  # rounded: 17 - 16.8 must count as 0.2, not 0.1999...
        wants = below > -stop if self._lead.get(key) else below >= max(start, 0.05)
        self._lead[key] = wants
        return wants

    def _sync_lead(self, key: str) -> None:
        if self.room_led(key):
            self.room_wants_heat(key)
        else:
            self._lead.pop(key, None)

    def cmd_temp(self, key: str, ent: str):
        """The target sent to a valve: always the room's real target (the dial shows what the room is aiming for)."""
        return self.ent_target(key, ent)

    async def _lead_refresh(self) -> None:
        """The room sensor changed: if a room's heat call flipped, tell its valves and the boiler now."""
        for key in self.rooms:
            if self.room_led(key):
                was = bool(self._lead.get(key))
                if self.room_wants_heat(key) != was:
                    await self.apply_room(key)
            else:
                self._lead.pop(key, None)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)
        self.evaluate_boiler()

    def room_tholds(self, key: str) -> list:
        out = []
        for ent in self.rooms[key]["climates"]:
            h = self.thold(ent)
            if h:
                out.append({"entity": ent, "temp": h["temp"], "until": h["until"], "boost": bool(h.get("boost"))})
        return out

    def _clear_tholds(self, key: str) -> bool:
        th, gone = self.data.get("tholds", {}), False
        for ent in self.rooms[key]["climates"]:
            gone = th.pop(ent, None) is not None or gone
        return gone

    async def set_thold(self, key: str, ent: str, temp: float, minutes: float | None = None, boost: bool = False, back=None) -> None:
        minutes = float(self.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES)) if minutes is None else minutes
        if minutes <= 0 or key not in self.rooms or ent not in self.rooms[key]["climates"]:
            return
        h = {"temp": float(temp), "until": self._hold_until(key, minutes).isoformat(), "mode": "heat"}
        if boost:
            h["boost"] = True
            if back:
                h["back"] = back
        self.data.setdefault("tholds", {})[ent] = h
        self._save()
        await self.apply_room(key)
        self.evaluate_boiler()

    def _hold_until(self, key: str, minutes: float):
        """A hold ends at the hold time or at the next schedule step, whichever comes first."""
        now = dt_util.now()
        steps = self.cool_steps(key) if self.cooling_mode else self.room_state(key)["steps"]
        end, nxt = now + timedelta(minutes=minutes), next_change(steps, now)
        if nxt is not None and nxt < end:
            end = nxt  # the next schedule step arrives before the time is up: the schedule takes over then
        return dt_util.as_utc(end)

    async def set_hold(self, key: str, temp: float, minutes: float | None = None) -> None:
        minutes = float(self.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES)) if minutes is None else minutes
        if minutes <= 0 or key not in self.rooms:
            return
        self.data.setdefault("holds", {})[key] = {"temp": float(temp), "until": self._hold_until(key, minutes).isoformat(), "mode": "cool" if self.cooling_mode else "heat"}
        self._save()
        await self.apply_room(key)
        self.evaluate_boiler()

    async def cancel_hold(self, key: str) -> None:
        if self.data.get("holds", {}).pop(key, None) is not None:
            self._save()
        if self._clear_tholds(key):
            self._save()
        await self._end_boost(key)
        if key in self.rooms and not self.room_state(key)["ha"]:  # a room on its own programme: also clear the thermostat's own override or boost
            for ent in self.rooms[key]["climates"]:
                await self._cancel_native(ent)
        await self.apply_room(key)
        self.evaluate_boiler()

    async def boost(self, key: str, minutes: float | None = None) -> None:
        """Raise a room by the boost amount for a while, whatever make of thermostat it has."""
        rs = self.room_state(key)
        if key not in self.rooms or self.cooling_mode or self.data["away"] or not rs["enabled"]:
            raise ValueError("Boost works on an enabled room, in heating mode, when Away mode is off")
        minutes = float(minutes or 60)
        delta = float(self.opts.get(CONF_BOOST_DELTA, BOOST_DELTA))
        if rs["ha"]:
            base = self.scheduled_temp(key)
            if base is None:
                raise ValueError("This room has no schedule to boost from")
            if len(self.rooms[key]["climates"]) > 1 and not self.room_led(key):
                await self._boost_each(key, minutes, delta)
                return
            top = 30.0
            for ent in self.rooms[key]["climates"]:
                st = self._usable(ent)
                if st is not None and st.attributes.get("max_temp") is not None:
                    top = min(top, float(st.attributes["max_temp"]))
            await self.set_hold(key, min(base + delta, top), minutes)
            return
        # a room that keeps its own programme: raise its current target, then put it back afterwards
        boosts = self.data.setdefault("boosts", {})
        old = boosts.get(key, {})
        prev, temps = dict(old.get("prev", {})), {}
        native = {30: "boost_30m", 60: "boost_1h", 120: "boost_2h", 180: "boost_3h"}.get(int(minutes))
        sent = 0
        for ent in self.rooms[key]["climates"]:
            st = self._usable(ent)
            cur = st.attributes.get("temperature") if st else None
            if st is None or not isinstance(cur, (int, float)):
                continue
            if native and self._native(ent, native):  # the thermostat's own boost, so the hub runs and ends it
                await self._climate("set_preset_mode", ent, preset_mode=native)
                sent += 1
                continue
            prev.setdefault(ent, cur)  # a second boost keeps the original target
            base = prev[ent]
            top = float(st.attributes.get("max_temp", 30) or 30)
            temps[ent] = min(float(base) + delta, top)
            await self._climate("set_temperature", ent, temperature=temps[ent])
        if not temps and not sent:
            raise ValueError("No thermostat in this room can be boosted right now")
        if not temps:
            self._save()
            self.evaluate_boiler()
            return
        boosts[key] = {"prev": prev, "temps": temps, "until": dt_util.as_utc(dt_util.now() + timedelta(minutes=minutes)).isoformat()}
        self._save()
        self.evaluate_boiler()

    async def _boost_each(self, key: str, minutes: float, delta: float) -> None:
        """Several thermostats in one room: each goes up by the boost amount from its own target, and goes back to what it was doing when the boost ends."""
        done = 0
        for ent in self.rooms[key]["climates"]:
            st = self._usable(ent)
            cur = self.ent_target(key, ent)
            if st is None or cur is None:
                continue
            prior = self.thold(ent)
            if prior and prior.get("boost"):
                back = prior.get("back")  # a second boost counts from what the first one replaced
                base = back["temp"] if back else self.target_temp(key)
            else:
                back, base = ({k: prior[k] for k in ("temp", "until", "mode")} if prior else None), cur
            top = float(st.attributes.get("max_temp", 30) or 30)
            await self.set_thold(key, ent, min(base + delta, top), minutes, boost=True, back=back)
            done += 1
        if not done:
            raise ValueError("No thermostat in this room can be boosted right now")

    async def advance(self, key: str) -> None:
        """Jump to the next schedule step's temperature now, until the step after it starts (like Wiser's Advance Schedule)."""
        rs = self.room_state(key)
        if key not in self.rooms or self.cooling_mode or self.data["away"] or not (rs["enabled"] and rs["ha"]):
            raise ValueError("Advance schedule works on a room that follows Climate Control's schedule, in heating mode")
        now = dt_util.now()
        steps = rs["steps"]
        nxt = next_change(steps, now)
        if nxt is None:
            raise ValueError("This room has no schedule steps")
        temp = active_temp(steps, nxt)
        after = next_change(steps, nxt)
        end = after if after is not None else nxt + timedelta(hours=24)
        if temp is None:
            raise ValueError("The next schedule step has no temperature")
        self.data.setdefault("holds", {})[key] = {"temp": float(temp), "until": dt_util.as_utc(end).isoformat(), "mode": "heat"}
        self._clear_tholds(key)
        self._save()
        await self.apply_room(key)
        self.evaluate_boiler()

    async def _end_boost(self, key: str) -> None:
        b = self.data.get("boosts", {}).pop(key, None)
        if not b:
            return
        for ent, prev in b["prev"].items():
            st = self._usable(ent)
            if st is not None and st.attributes.get("temperature") == b["temps"].get(ent):  # unchanged by hand since the boost
                if await self._cancel_native(ent):  # lets the thermostat drop its override instead of leaving one at the old temperature
                    continue
                await self._climate("set_temperature", ent, temperature=prev)
        self._save()
        self.evaluate_boiler()

    async def _expire_boosts(self, everything: bool = False) -> None:
        for key, b in list(self.data.get("boosts", {}).items()):
            until = dt_util.parse_datetime(b["until"])
            if everything or until is None or until <= dt_util.utcnow():
                await self._end_boost(key)

    def _expire_holds(self) -> None:
        holds = self.data.get("holds", {})
        gone = [k for k, h in holds.items() if (dt_util.parse_datetime(h["until"]) or dt_util.utcnow()) <= dt_util.utcnow()]
        for k in gone:
            holds.pop(k, None)
        th, now, changed = self.data.get("tholds", {}), dt_util.utcnow(), False
        for ent, h in list(th.items()):
            if (dt_util.parse_datetime(h["until"]) or now) <= now:
                back = h.get("back")
                if back and (dt_util.parse_datetime(back["until"]) or now) > now:
                    th[ent] = back  # the boost is over: back to the hold it replaced
                else:
                    th.pop(ent, None)
                changed = True
        if gone or changed:
            self._save()

    def source(self, key: str) -> str:
        return self.room_state(key).get("source", "auto")

    async def set_source(self, key: str, source: str) -> None:
        if source not in SOURCES:
            raise ValueError("Unknown heating source")
        self.room_state(key)["source"] = source
        self._save()
        await self.apply_room(key)
        self.evaluate_boiler()

    def cool_steps(self, key: str) -> dict:
        return self.room_state(key).setdefault("cool_steps", clean_steps({}))

    def scheduled_cool(self, key: str):
        """Cooling target from the room's cooling schedule; None (a gap, or a step set to 0 = off) means the AC stays off."""
        t = active_temp(self.cool_steps(key), dt_util.now())
        return None if t is None or t <= 0 else t

    def energy_sources(self) -> list[str]:
        return [e for e in (self.opts.get(CONF_OUTSIDE), self.opts.get(CONF_BATTERY_SOC)) if e] + energy.provider(self).watched()

    def room_state(self, key: str) -> dict:
        return self.data["rooms"].setdefault(key, {"enabled": True, "ha": False, "steps": clean_steps({})})

    # ---- lifecycle -----------------------------------------------------
    async def async_start(self) -> None:
        saved = await self._store.async_load()
        if saved:
            self.data.update(saved)
            self.data.pop("comp", None)  # the reading-compensation tables of 3.3.0 are no longer kept
        for key in self.rooms:
            self.room_state(key)
        if "call_on" in self.data:
            self._call_on = bool(self.data["call_on"])
        else:  # first start of this version: begin from what the switch is doing
            st = self.hass.states.get(self.boiler)
            self._call_on = st is not None and st.state == "on"
            self.data["call_on"], self.data["call_since"] = self._call_on, (st.last_changed if st is not None and self._call_on else dt_util.utcnow()).isoformat()
        climates = self.all_climates + [r["ac"] for r in self.rooms.values() if r["ac"]]  # air conditioners too, to notice manual changes
        if climates:
            self._unsubs.append(async_track_state_change_event(self.hass, climates, self._climate_changed))
        sensors = [r["sensor"] for r in self.rooms.values() if r["sensor"]]
        if sensors:
            self._unsubs.append(async_track_state_change_event(self.hass, sensors, self._sensor_changed))
        if self.ac_mode and self.energy_sources():
            self._unsubs.append(async_track_state_change_event(self.hass, self.energy_sources(), self._energy_changed))
        self._ticks = 0
        self._unsubs.append(async_track_state_change_event(self.hass, [self.boiler], self._boiler_changed))
        for ev in (ar.EVENT_AREA_REGISTRY_UPDATED, dr.EVENT_DEVICE_REGISTRY_UPDATED, er.EVENT_ENTITY_REGISTRY_UPDATED):
            self._unsubs.append(self.hass.bus.async_listen(ev, self._registry_changed))
        self._unsubs.append(async_call_later(self.hass, 30, lambda _n: self._pull_meters()))
        self._unsubs.append(async_call_later(self.hass, 20, self._adopt_all))
        self._unsubs.append(async_call_later(self.hass, 5, self._startup_apply))
        self._unsubs.append(async_track_time_interval(self.hass, self._tick, timedelta(minutes=1)))
        self.evaluate_boiler()

    async def async_stop(self) -> None:
        for u in self._unsubs:
            u()
        for c in self._guards.values():
            c()
        for c in self._manual.values():
            c()
        for o in self._own.values():
            o["cancel"]()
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
        self._last_cmd[entity] = time.monotonic()
        await self.hass.services.async_call("climate", service, {"entity_id": entity, **data}, blocking=True, context=self._ctx)

    def _native(self, entity: str, preset: str) -> bool:
        """True when the thermostat itself offers this preset (a Wiser thermostat offers boost_30m, cancel_overrides and so on)."""
        st = self._usable(entity)
        return st is not None and preset in (st.attributes.get("preset_modes") or [])

    async def _cancel_native(self, entity: str) -> bool:
        """Clear a thermostat's own override or boost, when it has one and offers cancel_overrides. Returns True if it did."""
        st = self._usable(entity)
        if st is None or not self._native(entity, "cancel_overrides"):
            return False
        a = st.attributes
        if not (a.get("is_override") or a.get("is_boosted") or str(a.get("preset_mode") or "").lower().startswith(("override", "boost"))):
            return False
        await self._climate("set_preset_mode", entity, preset_mode="cancel_overrides")
        return True

    def _usable(self, entity: str):
        st = self.hass.states.get(entity)
        return None if st is None or st.state in BAD else st

    # ---- room schedule -------------------------------------------------
    async def apply_room(self, key: str, force: bool = False) -> None:
        if self.data["away"] or key not in self.rooms:
            return
        self._sync_lead(key)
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
            target = max(float(st.attributes.get("min_temp", 0) or 0), self.cool_target(key))
            if st.attributes.get("temperature") != target:
                await self._climate("set_temperature", ac, temperature=target)
        elif method == "standby":
            if st.state != "off" and "off" in modes:
                await self._climate("set_hvac_mode", ac, hvac_mode="off")
        elif method == "ac":
            if "heat" in modes and st.state != "heat":
                await self._climate("set_hvac_mode", ac, hvac_mode="heat")
            temp = self.target_temp(key)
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
            temp = self.cmd_temp(key, ent)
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
        if flag == "ha" and not value:
            self.data.get("holds", {}).pop(key, None)
            self._clear_tholds(key)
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

    # ---- usage records -------------------------------------------------
    def _record_usage(self) -> None:
        """Once a minute: boiler on-time, rooms calling for heat, and each air conditioner's electricity, cost and heat."""
        now = dt_util.now()
        day = self.data.setdefault("usage", {}).setdefault(now.date().isoformat(), {})
        if self._call_on:
            day["boiler_min"] = day.get("boiler_min", 0) + 1
        rooms = day.setdefault("rooms", {})
        boiler_running = self._call_on
        flow, drop = float(self.opts.get(CONF_FLOW_TEMP, 74.0)), float(self.opts.get(CONF_FLOW_DROP, 20.0))
        for key, r in self.rooms.items():
            if boiler_running and r.get("rad_watts") and any(c in self._calling for c in r["climates"]):
                watts = usage.radiator_output(float(r["rad_watts"]), flow, drop, self._room_temps(key)[0])
                heat = day.setdefault("room_heat", {})
                kwh_heat = watts / 60000.0  # kWh in this minute
                heat[key] = heat.get(key, 0.0) + kwh_heat
                self._add_ac_equivalent(day, key, kwh_heat)
            if any((self._usable(c) or _Dummy).attributes.get("hvac_action") == "heating" for c in r["climates"]):
                rooms[key] = rooms.get(key, 0) + 1
        if self.ac_mode:
            ac_w = sum(w for r in self.rooms.values() if (w := self._watts(r["ac_power"])) is not None)
            price = energy.provider(self).price(now, ac_w, self.opts.get(CONF_AC_DRAW_W))[0]
            for key, r in self.rooms.items():
                w = self._watts(r["ac_power"]) if r["ac_power"] else None
                if w is None:
                    continue
                kwh = w / 60000.0
                rec = day.setdefault("ac", {}).setdefault(key, {"kwh": 0.0, "cost_p": 0.0, "heat_kwh": 0.0, "min": 0})
                rec["kwh"] += kwh
                rec["cost_p"] += kwh * price
                if w >= 150:
                    rec["min"] += 1
                if (self._usable(r["ac"]) or _Dummy).attributes.get("hvac_action") == "heating":
                    cop = self.energy(r["ac"]).get("cop")
                    if cop:
                        rec["heat_kwh"] += kwh * cop
        for old in sorted(self.data["usage"])[:-90]:
            self.data["usage"].pop(old, None)
        self._store.async_delay_save(lambda: self.data, 2)

    def _room_temps(self, key: str):
        """(room temperature, target) as the room's first thermostat reports them now."""
        for c in self.rooms[key]["climates"]:
            st = self._usable(c)
            if st is not None:
                cur, tgt = st.attributes.get("current_temperature"), st.attributes.get("temperature")
                return (cur if isinstance(cur, (int, float)) else None), (tgt if isinstance(tgt, (int, float)) else None)
        return None, None

    @callback
    def _boiler_changed(self, event) -> None:
        """When the boiler switch comes back after being unavailable, put it where the boiler call is."""
        new, old = event.data.get("new_state"), event.data.get("old_state")
        if new is None or new.state in BAD:
            return
        if old is None or old.state in BAD:
            self.hass.async_create_task(self._follow())

    @property
    def call_on(self) -> bool:
        return self._call_on

    async def _set_call(self, on: bool) -> None:
        """Start or end a boiler call: record it (on-time, starts, the call log), then have the switch follow if it can be reached."""
        if on == self._call_on:
            return
        self._call_on = on
        now = dt_util.utcnow()
        self.data["call_on"], self.data["call_since"] = on, now.isoformat()
        calls = self.data.setdefault("calls", [])
        if on:
            day = self.data.setdefault("usage", {}).setdefault(dt_util.now().date().isoformat(), {})
            day["boiler_starts"] = day.get("boiler_starts", 0) + 1
            rooms = {}
            for key in self.calling_rooms():
                cur, tgt = self._room_temps(key)
                rooms[key] = {"start_cur": cur, "start_tgt": tgt}
            calls.append({"start": now.isoformat(), "rooms": rooms})
            del calls[:-100]
        elif calls and "end" not in calls[-1]:
            calls[-1]["end"] = now.isoformat()
            for key, r in calls[-1]["rooms"].items():
                cur, tgt = self._room_temps(key)
                r.update({"end_cur": cur, "end_tgt": tgt, "peak": cur})
        self._save()
        await self._follow()

    async def _follow(self) -> None:
        """Make the boiler switch match the boiler call, when the switch can be reached."""
        st = self.hass.states.get(self.boiler)
        if st is None or st.state in BAD:
            return
        if (st.state == "on") != self._call_on:
            await self.hass.services.async_call("switch", "turn_on" if self._call_on else "turn_off", {"entity_id": self.boiler})

    def _track_overrun(self) -> None:
        """For half an hour after a call ends, remember the highest temperature each room reached: the overrun above its target."""
        now = dt_util.utcnow()
        for call in self.data.get("calls", [])[-3:]:
            if "end" not in call or call.get("final"):
                continue
            end = dt_util.parse_datetime(call["end"])
            for key, r in call["rooms"].items():
                cur, _ = self._room_temps(key)
                if cur is not None and (r.get("peak") is None or cur > r["peak"]):
                    r["peak"] = cur
            if end and now - end > timedelta(minutes=30):
                for r in call["rooms"].values():
                    if r.get("peak") is not None and r.get("start_tgt") is not None:
                        r["overrun"] = round(r["peak"] - r["start_tgt"], 1)  # against the target the call was made for
                call["final"] = True

    def _add_ac_equivalent(self, day: dict, key: str, heat_kwh: float) -> None:
        """What an air conditioner would have used for the same heat right now: electricity (kWh) and its cost (pence).
        Below the coldest point of the efficiency table the air conditioner is not used, so the gas cost is counted instead."""
        prov = energy.provider(self)
        if CONF_RATE_DAY not in self.opts and prov.source == "local":
            return
        profiles = self.opts.get(CONF_AC_PROFILES) or {}
        table_text = next((p.get(CONF_COP_TABLE) for p in profiles.values() if p.get(CONF_COP_TABLE)), None) or self.opts.get(CONF_COP_TABLE) or DEFAULTS.get(CONF_COP_TABLE)
        try:
            cop = cost.cop_at(cost.parse_cop_table(table_text), self._number(self.opts.get(CONF_OUTSIDE)))
        except (ValueError, TypeError):
            return
        eq = day.setdefault("room_ac_eq", {}).setdefault(key, {"kwh": 0.0, "cost_p": 0.0})
        if cop:
            price = prov.price(dt_util.now(), 0.0, self.opts.get(CONF_AC_DRAW_W))[0]
            eq["kwh"] += heat_kwh / cop
            eq["cost_p"] += heat_kwh / cop * price
        else:
            eq["cost_p"] += heat_kwh / (float(self.opts.get(CONF_BOILER_EFF, DEFAULTS[CONF_BOILER_EFF])) / 100.0) * prov.gas_price()

    def _pull_meters(self) -> None:
        """Yesterday's gas and electricity totals from the energy sensors the user chose, filed under the day they belong to."""
        prov = energy.provider(self)
        for conf, field in ((CONF_GAS_METER, "gas_kwh"), (CONF_ELEC_METER, "elec_kwh")):
            ent = prov.meter_entity(conf)
            st = self._usable(ent) if ent else None
            if st is None:
                continue
            try:
                val = float(st.state)
            except ValueError:
                continue
            when = dt_util.parse_datetime(str(st.attributes.get("latest_consumption_timestamp", "")))
            date = dt_util.as_local(when).date() if when else dt_util.now().date() - timedelta(days=1)
            self.data.setdefault("usage", {}).setdefault(date.isoformat(), {})[field] = round(val, 3)

    def usage_report(self) -> dict:
        """Daily records (newest first) with the derived figures the panel shows."""
        days = self.data.get("usage", {})
        eff, gas_p = float(self.opts.get(CONF_BOILER_EFF, DEFAULTS[CONF_BOILER_EFF])), energy.provider(self).gas_price()
        fit = usage.fit([(d.get("boiler_min", 0) / 60.0, d.get("gas_kwh")) for d in days.values() if d.get("gas_kwh") is not None])
        out = []
        for date in sorted(days, reverse=True)[:62]:
            d = days[date]
            hours = d.get("boiler_min", 0) / 60.0
            ac = d.get("ac", {})
            heat = sum(a["heat_kwh"] for a in ac.values())
            est = fit["per_hour"] * hours if fit else None
            out.append({
                "date": date, "room_heat": {k: round(v, 3) for k, v in d.get("room_heat", {}).items()}, "room_ac_eq": {k: {"kwh": round(v["kwh"], 3), "cost": round(v["cost_p"] / 100, 3)} for k, v in d.get("room_ac_eq", {}).items()}, "boiler_hours": round(hours, 2), "boiler_starts": d.get("boiler_starts", 0), "rooms": d.get("rooms", {}),
                "gas_kwh": d.get("gas_kwh"), "elec_kwh": d.get("elec_kwh"),
                "gas_heat_kwh_est": None if est is None else round(est, 2),
                "gas_heat_cost_est": None if est is None else round(est * gas_p / 100, 2),
                "ac": {k: {"kwh": round(a["kwh"], 3), "cost": round(a["cost_p"] / 100, 2), "heat_kwh": round(a["heat_kwh"], 2), "hours": round(a["min"] / 60, 2)} for k, a in ac.items()},
                "ac_kwh": round(sum(a["kwh"] for a in ac.values()), 3), "ac_cost": round(sum(a["cost_p"] for a in ac.values()) / 100, 2),
                "ac_heat_kwh": round(heat, 2), "ac_gas_equiv_cost": round(heat / (eff / 100.0) * gas_p / 100, 2),
            })
        return {"days": out, "fit": fit, "gas_price": gas_p, "boiler_eff": eff, "gas_meter": bool(self.opts.get(CONF_GAS_METER)), "elec_meter": bool(self.opts.get(CONF_ELEC_METER)),
                "rooms": {k: r["name"] for k, r in self.rooms.items()}, "calls": list(reversed(self.data.get("calls", [])))[:40]}

    def today(self) -> dict:
        """Today's running totals, for the daily sensors."""
        d = self.data.get("usage", {}).get(dt_util.now().date().isoformat(), {})
        eff, gas_p = float(self.opts.get(CONF_BOILER_EFF, DEFAULTS[CONF_BOILER_EFF])) / 100.0, energy.provider(self).gas_price()
        ac = d.get("ac", {})
        heat = sum(a["heat_kwh"] for a in ac.values())
        ac_cost = sum(a["cost_p"] for a in ac.values()) / 100.0
        return {
            "boiler_hours": round(d.get("boiler_min", 0) / 60.0, 2), "boiler_starts": d.get("boiler_starts", 0),
            "gas_heat_kwh": round(sum(d.get("room_heat", {}).values()) / eff, 3),
            "room_gas": {k: round(v / eff, 3) for k, v in d.get("room_heat", {}).items()},
            "ac_kwh": round(sum(a["kwh"] for a in ac.values()), 3), "ac_cost": round(ac_cost, 2),
            "ac_saving": round(heat / eff * gas_p / 100.0 - ac_cost, 2),
        }

    async def _tick(self, _now) -> None:
        self._record_usage()
        self._track_overrun()
        if self._ticks % 10 == 0:
            self._pull_meters()
        self._expire_holds()
        await self._expire_boosts()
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
            await self._expire_boosts(everything=True)
            self.data["pre_away"] = {
                "enabled": {k: self.room_state(k)["enabled"] for k in self.rooms},
                "targets": {c: (self._usable(c) or _Dummy).attributes.get("temperature") for r in self.rooms.values() for c in r["climates"]},
            }
            self.data["away"] = True
            self.data["holds"] = {}
            self.data["tholds"] = {}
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
        if new is not None and old is not None:
            self._maybe_manual(entity, event, new, old)
        if new is not None and entity in self.all_climates:
            self._adopt(entity, new)
        if not self.data["away"] or new is None or old is None or entity not in self.all_climates:
            return  # the frost guard is for radiator thermostats; air conditioners are simply switched off in Away mode
        if new.attributes.get("temperature") == old.attributes.get("temperature"):
            return
        if entity in self._guards:
            self._guards.pop(entity)()
        self._guards[entity] = async_call_later(self.hass, GUARD_SECONDS, partial(self._guard_due, entity))

    def _maybe_manual(self, entity: str, event, new, old) -> None:
        """A target change we did not make, on a room following its schedule, becomes a timed hold."""
        if self.data["away"] or event.context.id == self._ctx.id or old.state in BAD or new.state in BAD:
            return
        temp = new.attributes.get("temperature")
        if temp == old.attributes.get("temperature") or not isinstance(temp, (int, float)):
            return
        if float(self.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES)) <= 0 or time.monotonic() - self._last_cmd.get(entity, -999) < 2:
            return
        key = next((k for k, r in self.rooms.items() if entity in r["climates"] or entity == r["ac"]), None)
        if key is None or not self.room_state(key)["enabled"]:
            return
        if not self.room_state(key)["ha"]:
            self._maybe_own(key, entity, event, new, old)  # the thermostat runs its own programme: time-limit its override
            return
        method, is_ac = self.room_method(key), entity == self.rooms[key]["ac"]
        if is_ac:
            if method not in ("ac", "cool"):
                return
            desired = self.cool_target(key) if method == "cool" else self.target_temp(key)
            desired = None if desired is None else max(float(new.attributes.get("min_temp", 0) or 0), desired)
        else:
            if method in ("ac", "cool") or self.cooling_mode:
                return  # the valves are held shut while an air conditioner does the work
            desired = self.ent_target(key, entity)
            if self.room_led(key) and abs(float(temp) - self.cmd_temp(key, entity)) < 0.05:
                return  # what Climate Control itself sent to the valve
        if desired is not None and abs(float(temp) - desired) < 0.05:
            return
        if entity in self._manual:
            self._manual.pop(entity)()
        # wait a moment so several quick presses on a + button become one hold, using the final value
        self._manual[entity] = async_call_later(self.hass, 3, partial(self._manual_due, key, entity))

    def _maybe_own(self, key: str, entity: str, event, new, old) -> None:
        """A manual change on a thermostat that keeps its own programme: after the hold time, put it back on that programme."""
        if entity == self.rooms[key]["ac"] or self.cooling_mode:
            return
        minutes = float(self.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES))
        prev = old.attributes.get("temperature")
        pending = self._own.pop(key, None)
        if pending:
            pending["cancel"]()
            prev = pending["prev"]  # keep the temperature from before the first press
        by_user = bool(event.context.user_id) or bool(pending and pending["by_user"])
        self._own[key] = {
            "prev": prev, "by_user": by_user, "until": dt_util.utcnow() + timedelta(minutes=minutes),
            "cancel": async_call_later(self.hass, minutes * 60, partial(self._own_due, key, entity, prev, by_user, new.attributes.get("temperature"))),
        }

    def _adopt(self, entity: str, st) -> None:
        """A thermostat override with no timer (found at startup, or set on the thermostat): time it from when it really began."""
        if st is None or not st.attributes.get("is_override") or self.data["away"] or self.cooling_mode:
            return
        key = next((k for k, r in self.rooms.items() if entity in r["climates"]), None)
        if float(self.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES)) <= 0 or key is None or key in self._own or key in self._adopting:
            return
        rs = self.room_state(key)
        if not rs["enabled"] or rs["ha"]:
            return
        self._adopting.add(key)
        self.hass.async_create_task(self._adopt_timed(key, entity, st.attributes.get("temperature")))

    async def _override_since(self, entity: str):
        """When the thermostat's current override began: the start of the unbroken run of states with is_override set, from the recorder."""
        try:
            from homeassistant.components.recorder import get_instance, history
            now = dt_util.utcnow()

            def _query():
                return history.state_changes_during_period(self.hass, now - timedelta(hours=48), now, entity, no_attributes=False, include_start_time_state=True).get(entity, [])
            states = await get_instance(self.hass).async_add_executor_job(_query)
        except Exception:  # no recorder, or it is busy: the caller falls back to timing from now
            return None
        since = None
        for st in reversed(states):
            if not st.attributes.get("is_override"):
                break
            since = st.last_updated
        return since

    async def _adopt_timed(self, key: str, entity: str, temp) -> None:
        try:
            minutes = float(self.opts.get(CONF_HOLD_MINUTES, HOLD_MINUTES))
            since = await self._override_since(entity)
            now = dt_util.utcnow()
            until = (since if since is not None else now) + timedelta(minutes=minutes)
            if key in self._own:
                return
            if until <= now:
                await self._own_due(key, entity, None, False, temp, None)  # it has already lasted longer than the hold time
                return
            self._own[key] = {"prev": None, "by_user": False, "until": until,
                              "cancel": async_call_later(self.hass, (until - now).total_seconds(), partial(self._own_due, key, entity, None, False, temp))}
        finally:
            self._adopting.discard(key)

    @callback
    def _adopt_all(self, _now=None) -> None:
        for e in self.all_climates:
            self._adopt(e, self._usable(e))

    async def _own_due(self, key: str, entity: str, prev, by_user: bool, temp, _now) -> None:
        self._own.pop(key, None)
        if self.data["away"] or self.cooling_mode or not self.room_state(key)["enabled"] or self.room_state(key)["ha"]:
            return
        if await self._cancel_native(entity):
            return  # a Wiser-type thermostat: its own override is cleared and its own schedule resumes
        st = self._usable(entity)
        # any other make: only a change made through Home Assistant is put back, and only if nobody has changed it since
        if by_user and st is not None and isinstance(prev, (int, float)) and st.attributes.get("temperature") == temp:
            await self._climate("set_temperature", entity, temperature=prev)

    async def _manual_due(self, key: str, entity: str, _now) -> None:
        self._manual.pop(entity, None)
        st = self._usable(entity)
        temp = st.attributes.get("temperature") if st else None
        if isinstance(temp, (int, float)) and not self.data["away"]:
            if self.room_led(key) and abs(float(temp) - self.cmd_temp(key, entity)) < 0.05:
                return  # what Climate Control itself sent to the valve
            if entity != self.rooms[key]["ac"] and len(self.rooms[key]["climates"]) > 1 and not self.room_led(key):
                sched = self.target_temp(key)
                if sched is not None and abs(float(temp) - sched) < 0.05:
                    if self.data.get("tholds", {}).pop(entity, None) is not None:
                        self._save()  # set back to what the room wants: no hold needed
                    return
                await self.set_thold(key, entity, float(temp))  # only this thermostat is held; the others stay on the room schedule
            else:
                await self.set_hold(key, float(temp))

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
        """The entities that feed a room reading to a valve: (mode entity, number entity), or (None, None) when the valve has none.

        Two layouts: a switch "...external_temperature_sensor" with a number "...external_temperature_sensor_value",
        or (Zigbee2MQTT SONOFF valves) a select "...temperature_sensor_select" (local_temperature / remote_temperature)
        with a number "...external_temperature_input"."""
        reg = er.async_get(self.hass)
        ent = reg.async_get(climate)
        mode = num = None
        if ent and ent.device_id:
            for e in er.async_entries_for_device(reg, ent.device_id):
                eid = e.entity_id
                if e.domain == "switch" and eid.endswith("external_temperature_sensor"):
                    mode = eid
                elif e.domain == "select" and eid.endswith("temperature_sensor_select"):
                    mode = eid
                elif e.domain == "number" and ("external_temperature_sensor_value" in eid or eid.endswith("external_temperature_input")):
                    num = eid
        return mode, num

    async def _set_external_mode(self, mode: str, on: bool) -> None:
        """Switch a valve between its own reading and the room reading we send it."""
        st = self.hass.states.get(mode)
        if st is None or st.state in BAD:
            return
        if mode.startswith("select."):
            want = "remote_temperature" if on else "local_temperature"
            if st.state != want and want in (st.attributes.get("options") or [want]):
                await self.hass.services.async_call("select", "select_option", {"entity_id": mode, "option": want})
        elif st.state != ("on" if on else "off"):
            await self.hass.services.async_call("switch", "turn_on" if on else "turn_off", {"entity_id": mode})

    @callback
    def _sensor_changed(self, _event) -> None:
        self.hass.async_create_background_task(self._sensor_update(), "climate_control_push_external")

    async def _sensor_update(self) -> None:
        await self._push_external()
        await self._lead_refresh()

    async def _push_external(self, refresh: bool = False) -> None:
        """Feed a room's temperature sensor to valves that accept an external reading.

        A valve falls back to its own reading if it is not refreshed for a while, so the value is also re-sent every few minutes (refresh)."""
        for r in self.rooms.values():
            if not r["sensor"]:
                continue
            src = self._usable(r["sensor"])
            try:
                val = round(float(src.state) + r.get("sensor_offset", 0.0), 1) if src else None
            except ValueError:
                val = None
            for c in r["climates"]:
                mode, num = self._external_entities(c)
                if not mode or not num:
                    continue
                if val is None:
                    await self._set_external_mode(mode, False)  # no room reading: the valve uses its own again
                    continue
                cur = self._usable(num)
                try:
                    cur_v = float(cur.state) if cur else None
                except ValueError:
                    cur_v = None
                if refresh or cur_v is None or abs(cur_v - val) > 0.05:
                    await self.hass.services.async_call("number", "set_value", {"entity_id": num, "value": val})
                await self._set_external_mode(mode, True)

    # ---- boiler --------------------------------------------------------
    @property
    def boiler_climates(self) -> list[str]:
        """Thermostats that count towards boiler calls (all, unless one is set to 'counts towards boiler calls: off')."""
        t = self.opts.get(CONF_THERMOSTATS) or {}
        return [c for c in self.all_climates if (t.get(c) or {}).get(CONF_BOILER_CALL, True)]

    def _demand_pct(self, climate: str):
        """The valve's own heating-demand percentage (a Wiser thermostat reports one), or None when its device has none.
        It stays steady while the thermostat's 'heating' flag flickers."""
        if climate not in self._dem_ent:
            found = None
            reg = er.async_get(self.hass)
            ent = reg.async_get(climate)
            if ent and ent.device_id:
                for e in er.async_entries_for_device(reg, ent.device_id):
                    if e.domain == "sensor" and "heating_demand" in e.entity_id:
                        found = e.entity_id
                        break
            self._dem_ent[climate] = found
        eid = self._dem_ent[climate]
        st = self._usable(eid) if eid else None
        try:
            return float(st.state) if st else None
        except ValueError:
            return None

    def demand(self) -> bool:
        boiler_on = self._call_on
        start, stop = float(self.opts.get(CONF_HEAT_START_GAP, 0.0)), float(self.opts.get(CONF_HEAT_STOP_GAP, 0.0))
        result = False
        for c in self.boiler_climates:
            st = self._usable(c)
            if st is None:
                self._calling.discard(c)
                continue
            key = next((k for k, r in self.rooms.items() if c in r["climates"]), None)
            if key is not None and self.room_led(key):
                if self.room_wants_heat(key):  # the room sensor decides, not the valve
                    self._calling.add(c)
                    result = True
                else:
                    self._calling.discard(c)
                continue
            if self.data["away"]:
                t = st.attributes.get("current_temperature")
                if isinstance(t, (int, float)) and t < self.frost + (1 if boiler_on else 0):
                    result = True
            elif st.attributes.get("hvac_action") != "heating" and not (self._demand_pct(c) or 0) > 0:
                self._calling.discard(c)  # neither 'heating' nor any heating demand
            else:
                cur, tgt = st.attributes.get("current_temperature"), st.attributes.get("temperature")
                if not isinstance(cur, (int, float)) or not isinstance(tgt, (int, float)):
                    wants = True  # cannot tell how far off it is: trust the thermostat
                elif c in self._calling:
                    wants = cur < tgt + stop  # already calling: carry on until it is this far above the target
                else:
                    wants = round(tgt - cur, 2) >= start  # not calling yet: wait until it is far enough below the target
                if wants:
                    self._calling.add(c)
                    result = True
                else:
                    self._calling.discard(c)
        return result

    def calling_rooms(self) -> list[str]:
        """Keys of the rooms currently calling for heat (after the start and stop gap)."""
        self.demand()
        return [k for k, r in self.rooms.items() if any(c in self._calling for c in r["climates"])]

    @callback
    def evaluate_boiler(self) -> None:
        want = self.demand()
        if self._boiler_task and not self._boiler_task.done():
            if self._boiler_want == want:
                return  # already waiting to do exactly this: restarting it would keep resetting the off delay and the boiler would never switch off
            self._boiler_task.cancel()
        self._boiler_want = want
        # a background task: the boiler waits (off delay, minimum on time) can last minutes and must not hold up Home Assistant starting
        self._boiler_task = self.hass.async_create_background_task(self._boiler_run(), "climate_control_boiler")

    def _remaining(self, key: str) -> float:
        """Seconds left of a minimum time, counted from when the boiler call last changed."""
        since = dt_util.parse_datetime(self.data.get("call_since") or "")
        age = (dt_util.utcnow() - since).total_seconds() if since else 1e9
        return max(0.0, float(self.opts.get(key, DEFAULTS.get(key, 0))) - age)

    async def _boiler_run(self) -> None:
        try:
            if self.demand():
                if not self._call_on:
                    await asyncio.sleep(max(float(self.opts.get(CONF_ON_DELAY, DEFAULTS[CONF_ON_DELAY])), self._remaining(CONF_MIN_OFF)))  # demand must last the on delay (a flip to "no demand" cancels this task and restarts the count)
                    if self.demand():
                        await self._set_call(True)
                else:
                    await self._follow()
            else:
                if self._call_on:
                    await asyncio.sleep(float(self.opts.get(CONF_OFF_DELAY, DEFAULTS[CONF_OFF_DELAY])))
                    if self.demand():
                        return
                    await asyncio.sleep(self._remaining(CONF_MIN_ON))
                    if not self.demand():
                        await self._set_call(False)
                else:
                    await self._follow()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Boiler control failed")


class _Dummy:
    state = None
    attributes: dict = {}
