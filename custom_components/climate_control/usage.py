"""Heating usage maths. Pure functions, no Home Assistant imports."""
from __future__ import annotations


def fit(points: list[tuple[float, float]]):
    """Least squares line through (boiler hours, gas kWh) for days with both. Returns {per_hour, base, days} or None.
    per_hour is the gas the boiler uses for each hour it runs on a heating call; base is the rest of the day (hot water, cooking)."""
    pts = [(x, y) for x, y in points if x is not None and y is not None]
    n = len(pts)
    if n < 5:
        return None
    mx, my = sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    if sxx < 0.25:  # the boiler ran for about the same time every day: nothing to learn from
        return None
    slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
    if slope <= 0:
        return None
    return {"per_hour": round(slope, 3), "base": round(max(0.0, my - slope * mx), 2), "days": n}


def radiator_output(rated_w: float, flow: float, drop: float, room: float | None) -> float:
    """Watts a radiator gives now. The rating is for water averaging 50 C above the room; output scales with that difference to the power 1.3."""
    room = 20.0 if room is None else room
    mean_water = flow - drop / 2.0
    diff = mean_water - room
    if diff <= 0 or rated_w <= 0:
        return 0.0
    return rated_w * (diff / 50.0) ** 1.3
