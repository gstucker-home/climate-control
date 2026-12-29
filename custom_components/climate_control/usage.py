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
