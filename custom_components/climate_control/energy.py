"""Where electricity and gas prices come from: Energy Advisor when it is set up and answering, otherwise the tariff and
battery settings typed into Climate Control. Climate Control never depends on Energy Advisor: it only reads its entities,
and falls back to its own settings the moment they are missing or unavailable."""
from __future__ import annotations

from homeassistant.helpers import entity_registry as er

from . import cost
from .const import *

ADVISOR = "energy_advisor"
NUMBERS = ("grid_price", "effective_price", "gas_price", "headroom_essential_w")
TEXTS = ("band", "cheap_source")
BAD = ("unknown", "unavailable", "none", "")


def advisor_installed(hass) -> bool:
    """True when an Energy Advisor config entry is set up (whether or not it is answering right now)."""
    return any(e.state.value == "loaded" for e in hass.config_entries.async_entries(ADVISOR))


def advisor_entity(hass, key: str) -> str | None:
    return er.async_get(hass).async_get_entity_id("sensor", ADVISOR, f"{ADVISOR}_{key}")


def advisor_values(hass) -> dict | None:
    """Energy Advisor's current figures, or None when it is missing or not answering (so callers fall back)."""
    if not advisor_installed(hass):
        return None
    out: dict = {}
    for key in NUMBERS + TEXTS:
        eid = advisor_entity(hass, key)
        st = hass.states.get(eid) if eid else None
        if st is None or str(st.state).lower() in BAD:
            continue
        if key in NUMBERS:
            try:
                out[key] = float(st.state)
            except ValueError:
                continue
        else:
            out[key] = st.state
    return out if "grid_price" in out and "band" in out else None


class LocalProvider:
    """The v2 behaviour: tariff and battery maths from the settings typed here."""
    source = "local"

    def __init__(self, m) -> None:
        self.m = m

    def electric(self, now, ac_w, ac_draw):
        return None  # cost.snapshot does its own maths

    def price(self, now, ac_w, ac_draw) -> tuple[float, str]:
        m = self.m
        return cost.electric_price(now, {**DEFAULTS, **m.opts}, m._number(m.opts.get(CONF_BATTERY_SOC)), m._watts(m.opts.get(CONF_BATTERY_PSENSOR)), ac_w)

    def gas_price(self) -> float:
        return float(self.m.opts.get(CONF_GAS_PRICE, DEFAULTS[CONF_GAS_PRICE]))

    def meter_entity(self, conf: str) -> str | None:
        return self.m.opts.get(conf)

    def watched(self) -> list[str]:
        return []


class AdvisorProvider(LocalProvider):
    """Prices, gas price and meters come from Energy Advisor's entities."""
    source = "advisor"

    def __init__(self, m, values: dict) -> None:
        super().__init__(m)
        self.values = values

    def electric(self, now, ac_w, ac_draw):
        return cost.advisor_price(self.values, ac_w, float(ac_draw or DEFAULTS[CONF_AC_DRAW_W]))

    def price(self, now, ac_w, ac_draw) -> tuple[float, str]:
        return self.electric(now, ac_w, ac_draw)

    def gas_price(self) -> float:
        return self.values.get("gas_price", super().gas_price())

    def meter_entity(self, conf: str) -> str | None:
        """A meter sensor chosen here wins; otherwise Energy Advisor's passthrough."""
        return self.m.opts.get(conf) or advisor_entity(self.m.hass, {CONF_GAS_METER: "gas_yesterday", CONF_ELEC_METER: "electricity_yesterday"}.get(conf, ""))

    def watched(self) -> list[str]:
        return [e for k in ("grid_price", "effective_price", "band", "headroom_essential_w") if (e := advisor_entity(self.m.hass, k))]


def provider(m) -> LocalProvider:
    values = advisor_values(m.hass)
    return AdvisorProvider(m, values) if values else LocalProvider(m)


def status(m) -> dict:
    """For the panel: where energy figures come from, and whether Energy Advisor is installed but not answering."""
    installed = advisor_installed(m.hass)
    prov = provider(m)
    return {"energy_source": prov.source, "advisor_installed": installed, "advisor_fallback": installed and prov.source == "local"}
