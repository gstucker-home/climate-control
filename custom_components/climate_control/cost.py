"""Heating cost maths: gas versus air conditioning. Pure functions, no Home Assistant imports."""
from __future__ import annotations

from datetime import datetime

from .const import *


def parse_minutes(text: str) -> int:
    """'HH:MM' or 'HH:MM:SS' to minutes after midnight."""
    parts = str(text).split(":")
    return int(parts[0]) * 60 + int(parts[1])


def is_night(now: datetime, start: str, end: str) -> bool:
    n, a, b = now.hour * 60 + now.minute, parse_minutes(start), parse_minutes(end)
    if a == b:
        return False
    return a <= n < b if a < b else (n >= a or n < b)


def parse_cop_table(text: str) -> list[tuple[float, float]]:
    """'7: 4.5, 2: 3.8, -7: 2.8' -> sorted [(-7, 2.8), (2, 3.8), (7, 4.5)]. Raises ValueError when invalid."""
    pts: dict[float, float] = {}
    for chunk in str(text).replace("\n", ",").replace(";", ",").split(","):
        if not chunk.strip():
            continue
        t, _, c = chunk.partition(":")
        if not _:
            raise ValueError(chunk)
        temp, cop = float(t), float(c)
        if cop <= 0:
            raise ValueError(chunk)
        pts[temp] = cop
    if len(pts) < 2:
        raise ValueError("need at least two points")
    return sorted(pts.items())


def cop_at(table: list[tuple[float, float]], outside: float | None) -> float | None:
    """Efficiency at an outside temperature. None below the coldest point in the table (outside the unit's rated range)."""
    if outside is None:
        return None
    if outside < table[0][0]:
        return None
    if outside >= table[-1][0]:
        return table[-1][1]
    for (t0, c0), (t1, c1) in zip(table, table[1:]):
        if t0 <= outside <= t1:
            return c0 + (c1 - c0) * (outside - t0) / (t1 - t0)
    return None


def gas_heat_cost(gas_price: float, boiler_eff_percent: float) -> float:
    """Pence per kWh of heat from the boiler."""
    return gas_price / (boiler_eff_percent / 100.0)


def electric_price(now: datetime, o: dict, soc: float | None = None, battery_w: float | None = None, ac_w: float = 0.0) -> tuple[float, str]:
    """Pence per kWh of electricity right now, and which band: 'peak', 'day', 'night' or 'battery'.
    A peak window (for example 16:00-19:00) wins over everything else when the tariff has a peak rate."""
    day, night, peak = float(o[CONF_RATE_DAY]), float(o[CONF_RATE_NIGHT]), float(o.get(CONF_RATE_PEAK) or 0)
    if peak > 0 and is_night(now, o.get(CONF_PEAK_START, "16:00:00"), o.get(CONF_PEAK_END, "19:00:00")):
        base, band = peak, "peak"
    elif is_night(now, o[CONF_NIGHT_START], o[CONF_NIGHT_END]):
        base, band = night, "night"
    else:
        base, band = day, "day"
    available = o.get(CONF_BATTERY) and soc is not None and soc > float(o.get(CONF_BATTERY_RESERVE, 0)) and band in ("day", "peak")
    if available:
        # Battery was charged at the night rate; it loses a little in the round trip.
        from_battery = night / (float(o.get(CONF_BATTERY_RT, 100)) / 100.0)
        if from_battery < base:
            share = 1.0
            max_w = float(o.get(CONF_BATTERY_MAX_KW) or 0) * 1000
            if max_w > 0 and battery_w is not None:
                # Spare output: what the battery can still give, plus what the running air conditioners already take from it.
                spare = max(0.0, max_w - max(battery_w, 0.0) + max(ac_w, 0.0))
                share = min(1.0, spare / max(float(o.get(CONF_AC_DRAW_W) or 1000), 1.0))
            if share >= 0.99:
                return from_battery, "battery"
            if share > 0:
                return share * from_battery + (1 - share) * base, "mixed"
    return base, band


def advisor_price(adv: dict, ac_w: float = 0.0, ac_draw_w: float = 1000.0) -> tuple[float, str]:
    """Pence per kWh for an air conditioner, from Energy Advisor's figures, and the band: 'night', 'day', 'peak', 'solar',
    'battery' or 'mixed'. Same idea as electric_price: the cheap supply covers the unit only as far as the headroom allows.
    The headroom already counts the unit's own running draw as house load, so that draw is added back before comparing."""
    grid, eff, band = float(adv["grid_price"]), adv.get("effective_price"), adv["band"]
    if band == "night" or eff is None or float(eff) >= grid:
        return grid, band
    eff = float(eff)
    head = adv.get("headroom_essential_w")
    share = 1.0 if head is None else min(1.0, max(0.0, (float(head) + max(ac_w, 0.0)) / max(ac_draw_w, 1.0)))
    if share >= 0.99:
        return eff, "solar" if adv.get("cheap_source") == "solar" else "battery"
    if share > 0:
        return share * eff + (1 - share) * grid, "mixed"
    return grid, band


def decide(gas_cost: float, ac_cost: float | None, current: str | None = None, margin: float = 0.05) -> str:
    """'ac' or 'gas'. A margin and the current choice stop it flipping on tiny differences."""
    if ac_cost is None:
        return "gas"
    if current == "ac":
        return "ac" if ac_cost < gas_cost * (1 + margin) else "gas"
    return "ac" if ac_cost < gas_cost * (1 - margin) else "gas"


def snapshot(o: dict, now: datetime, outside: float | None, soc: float | None, current: str | None = None, battery_w: float | None = None, ac_w: float = 0.0, electric: tuple[float, str] | None = None) -> dict:
    """Everything the sensors and panel need, in one dict. `electric` (price, band) replaces the built-in tariff and battery maths."""
    cfg = {**DEFAULTS, **o}
    try:
        table = parse_cop_table(cfg[CONF_COP_TABLE])
    except ValueError:
        table = None
    price, band = electric if electric is not None else electric_price(now, cfg, soc, battery_w, ac_w)
    gas = gas_heat_cost(float(cfg[CONF_GAS_PRICE]), float(cfg[CONF_BOILER_EFF]))
    cop = cop_at(table, outside) if table else None
    ac = price / cop if cop else None
    if table is None:
        reason = "The efficiency table is not valid."
    elif outside is None:
        reason = "No outside temperature."
    elif cop is None:
        reason = f"Outside {outside:.1f} °C is colder than the efficiency table goes."
    else:
        reason = ""
    return {
        "electric_price": round(price, 2), "band": band, "gas_cost": round(gas, 2),
        "ac_cost": None if ac is None else round(ac, 2), "cop": None if cop is None else round(cop, 2),
        "outside": outside, "cheapest": decide(gas, ac, current), "reason": reason,
    }
