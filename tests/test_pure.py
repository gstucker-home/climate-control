"""Tests for the parts of Climate Control that need no Home Assistant: costs, schedules, usage maths.
Run:  python tests/test_pure.py"""
import datetime as dt, importlib.util, os, sys, types

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components", "climate_control")
pkg = types.ModuleType("cc"); pkg.__path__ = [BASE]; sys.modules["cc"] = pkg


def load(name):
    spec = importlib.util.spec_from_file_location("cc." + name, os.path.join(BASE, name + ".py"))
    mod = importlib.util.module_from_spec(spec); sys.modules["cc." + name] = mod; spec.loader.exec_module(mod); return mod


const, cost, schedule, usage = load("const"), load("cost"), load("schedule"), load("usage")
from cc.const import *  # noqa: E402

T = lambda h, m, d=28: dt.datetime(2026, 12, d, h, m)
o = {**DEFAULTS, CONF_GAS_PRICE: 7.59, CONF_RATE_DAY: 30.49, CONF_RATE_NIGHT: 12.68, CONF_BOILER_EFF: 88, CONF_COP_TABLE: "7: 4.5, 2: 3.8, -2: 3.3, -7: 2.8"}

# cost
t = cost.parse_cop_table(o[CONF_COP_TABLE])
assert cost.cop_at(t, 7) == 4.5 and cost.cop_at(t, 20) == 4.5 and cost.cop_at(t, -7) == 2.8 and cost.cop_at(t, -8) is None and cost.cop_at(t, None) is None
assert abs(cost.cop_at(t, 4.5) - 4.15) < 1e-9
assert cost.is_night(T(0, 30), "00:30:00", "07:30:00") and not cost.is_night(T(7, 30), "00:30:00", "07:30:00") and not cost.is_night(T(0, 29), "00:30:00", "07:30:00")
assert cost.is_night(T(23, 0), "22:00", "06:00") and cost.is_night(T(5, 0), "22:00", "06:00") and not cost.is_night(T(12, 0), "22:00", "06:00")
assert abs(cost.gas_heat_cost(7.59, 88) - 8.625) < 0.01
assert cost.decide(10, 9.8, None) == "gas" and cost.decide(10, 9.8, "ac") == "ac" and cost.decide(10, 10.6, "ac") == "gas" and cost.decide(10, None) == "gas"
for bad in ["7:", "abc", "7: 4", "5: -1"]:
    try: cost.parse_cop_table(bad); raise SystemExit("not rejected: " + bad)
    except ValueError: pass
s = cost.snapshot(o, T(3, 0), 4, None); assert s["cheapest"] == "ac" and s["band"] and s["cop"]
s = cost.snapshot(o, T(14, 0), -9, None); assert s["cheapest"] == "gas"  # too cold for the efficiency table: gas

# schedule
steps = schedule.clean_steps({"mon": [{"start": "18:00", "temp": 21}, {"start": "06:30", "temp": 19}]})
assert [x["start"] for x in steps["mon"]] == ["06:30", "18:00"] and steps["tue"] == []
mon = dt.datetime(2026, 12, 28, 7, 0)  # a Monday
assert schedule.active_temp(steps, mon) == 19 and schedule.active_temp(steps, mon.replace(hour=19)) == 21
assert schedule.active_temp(steps, mon.replace(hour=5)) == 21  # carries over from the last step of the previous week
assert schedule.active_temp(schedule.clean_steps({}), mon) is None
assert schedule.next_change(steps, mon) == mon.replace(hour=18, minute=0)
try: schedule.clean_steps({"mon": [{"start": "xx", "temp": 1}]}); raise SystemExit("bad time accepted")
except ValueError: pass

# usage
assert abs(usage.radiator_output(1000, 74, 20, 20) - 847) < 3 and usage.radiator_output(1000, 74, 20, 17) > 847
assert usage.radiator_output(1000, 30, 10, 40) == 0 and usage.radiator_output(0, 74, 20, 20) == 0
assert usage.fit([(1, 10)] * 4) is None  # too few days
pts = [(h, 5 + 8 * h) for h in (1, 2, 3, 4, 5, 6)]
f = usage.fit(pts); assert f and abs(f["per_hour"] - 8) < 0.01 and abs(f["base"] - 5) < 0.1
assert usage.fit([(2, 20)] * 8) is None  # no variation: nothing to learn
# Energy Advisor: its figures must give the same price as the built-in battery maths when fed the equivalent situation
bo = {**o, CONF_BATTERY: True, CONF_BATTERY_MAX_KW: 3.0, CONF_BATTERY_RT: 90, CONF_BATTERY_RESERVE: 20, CONF_RATE_PEAK: 0.0}
batt = 12.68 / 0.9                                             # what a battery kWh costs: night rate over round-trip efficiency
adv = lambda load_w, band="day", src="battery", eff=batt: {"grid_price": 30.49, "effective_price": eff, "band": band, "cheap_source": src, "headroom_essential_w": 3000 - load_w}
for batt_w, ac_w, draw in ((1000, 500, 1000), (2800, 0, 1000), (3000, 0, 1000), (0, 0, 1000), (1500, 900, 1200)):
    local = cost.electric_price(T(12, 0), bo, 80, batt_w, ac_w)
    remote = cost.advisor_price(adv(batt_w), ac_w, draw)       # house load equals what the battery supplies (no solar)
    bo2 = {**bo, CONF_AC_DRAW_W: draw}
    local = cost.electric_price(T(12, 0), bo2, 80, batt_w, ac_w)
    assert abs(local[0] - remote[0]) < 1e-9 and local[1] == remote[1], (batt_w, ac_w, draw, local, remote)
assert cost.advisor_price(adv(0, band="night", eff=30.49), 0, 1000) == (30.49, "night")      # night: the grid price, whatever the effective price says
assert cost.advisor_price({"grid_price": 30.49, "effective_price": 30.49, "band": "day"}, 0, 1000) == (30.49, "day")  # nothing cheaper on offer
assert cost.advisor_price(adv(3000), 0, 1000) == (30.49, "day")                                # no headroom at all: grid price
assert cost.advisor_price(adv(0, src="solar", eff=12.0), 0, 1000) == (12.0, "solar")         # solar spare is labelled as solar
assert cost.advisor_price({"grid_price": 30.49, "band": "peak"}, 0, 1000) == (30.49, "peak")  # no effective price published
assert cost.advisor_price({"grid_price": 30.49, "effective_price": 12.0, "band": "day"}, 0, 1000) == (12.0, "battery")  # no headroom figure: assume it fits
snap = cost.snapshot(bo, T(12, 0), 5.0, None, None, None, 0.0, electric=(10.0, "solar"))
assert snap["electric_price"] == 10.0 and snap["band"] == "solar" and snap["ac_cost"] is not None
assert cost.snapshot(bo, T(12, 0), 5.0, 80, None, 0, 0.0)["electric_price"] == round(cost.electric_price(T(12, 0), bo, 80, 0, 0.0)[0], 2)  # no override: unchanged

print("all pure tests passed")
