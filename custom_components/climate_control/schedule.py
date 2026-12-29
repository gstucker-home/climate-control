"""Pure schedule logic: each step runs until the next step starts (like Wiser)."""
from __future__ import annotations

from datetime import datetime

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def clean_steps(steps: dict) -> dict:
    """Validate and sort a {day: [{start, temp}]} mapping."""
    out = {}
    for day in DAYS:
        day_steps = []
        for s in (steps or {}).get(day, []):
            start = str(s["start"])[:5]
            _minutes(start)  # raises ValueError if malformed
            day_steps.append({"start": start, "temp": float(s["temp"])})
        day_steps.sort(key=lambda s: _minutes(s["start"]))
        out[day] = day_steps
    return out


def active_temp(steps: dict, now: datetime) -> float | None:
    """Setpoint at `now`: the latest started step, carrying over from earlier days."""
    if not any(steps.get(d) for d in DAYS):
        return None
    now_min = now.hour * 60 + now.minute
    idx = now.weekday()
    today = [s for s in steps.get(DAYS[idx], []) if _minutes(s["start"]) <= now_min]
    if today:
        return today[-1]["temp"]
    for back in range(1, 8):
        prev = steps.get(DAYS[(idx - back) % 7], [])
        if prev:
            return prev[-1]["temp"]
    return None


def next_change(steps: dict, now: datetime):
    """When the next step starts after `now` (a datetime, same timezone as now), or None when there are no steps."""
    from datetime import timedelta
    for offset in range(0, 8):
        day = now + timedelta(days=offset)
        for s in sorted(steps.get(DAYS[day.weekday()], []), key=lambda s: _minutes(s["start"])):
            h, m = divmod(_minutes(s["start"]), 60)
            when = day.replace(hour=h, minute=m, second=0, microsecond=0)
            if when > now:
                return when
    return None
