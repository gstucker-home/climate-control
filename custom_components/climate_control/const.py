"""Constants for Climate Control."""
DOMAIN = "climate_control"
CONF_BOILER = "boiler_switch"
CONF_FROST = "frost_temp"
CONF_ON_DELAY = "on_delay_seconds"  # a room must keep asking for heat this long before the boiler is called
CONF_MIN_ON = "min_on_seconds"
CONF_MIN_OFF = "min_off_seconds"
CONF_OFF_DELAY = "off_delay_seconds"
CONF_HEAT_START_GAP = "heat_start_gap"  # degrees below target before a room may call the boiler
CONF_HEAT_STOP_GAP = "heat_stop_gap"    # degrees above target before it stops calling
CONF_ROOMS = "rooms"  # before 2.1.0 only: rooms are now Home Assistant areas, and this list is migrated away
CONF_AREA_KEYS = "area_keys"  # {area_id: key}: the key an area's data and entities were stored under before areas were used directly
CONF_THERMOSTATS = "thermostats"  # {climate entity: {radiator_watts, temp_sensor}}: settings that belong to one radiator thermostat
CONF_BOILER_CALL = "boiler_call"  # per thermostat: False keeps it controlled and scheduled but out of boiler demand, calls and gas figures
CONF_AC_AREAS = "ac_areas"  # {area_id: air conditioner entity}: used only when the unit has no area of its own
CONF_ROOM_NAME = "name"
CONF_CLIMATE = "climate_entity"  # legacy single thermostat
CONF_CLIMATES = "climates"
CONF_SENSOR = "temp_sensor"
CONF_SENSOR_OFFSET = "sensor_offset"  # degrees added to that room sensor's reading (a stat that reads low or high); default 0
CONF_MODE = "heating_mode"
MODE_COMBI = "combi"
MODE_COMBI_AC = "combi_ac"
CONF_GAS_PRICE = "gas_price"          # pence per kWh of gas
CONF_BOILER_EFF = "boiler_efficiency"  # percent
CONF_RATE_DAY = "rate_day"            # pence per kWh
CONF_RATE_NIGHT = "rate_night"        # pence per kWh
CONF_NIGHT_START = "night_start"
CONF_NIGHT_END = "night_end"
CONF_BATTERY_MAX_KW = "battery_max_kw"        # maximum battery output; 0 = do not limit
CONF_BATTERY_PSENSOR = "battery_power_sensor"  # live battery power, watts, positive = discharging
CONF_AC_DRAW_W = "ac_draw_w"                  # typical electrical draw of an air conditioner running, watts
CONF_AC_POWER = "ac_power"                    # per room: power sensor measuring that air conditioner (Shelly EM channel)
CONF_RATE_PEAK = "rate_peak"        # pence per kWh; 0 means the tariff has no peak rate
CONF_PEAK_START = "peak_start"
CONF_PEAK_END = "peak_end"
CONF_OUTSIDE = "outside_sensor"
CONF_COP_TABLE = "cop_table"
CONF_BATTERY = "battery_enabled"
CONF_BATTERY_SOC = "battery_soc"
CONF_BATTERY_RT = "battery_roundtrip"  # percent
CONF_BATTERY_RESERVE = "battery_reserve"  # percent
CONF_HOLD_MINUTES = "hold_minutes"    # how long a manual temperature change is kept (0 = the schedule wins at once)
CONF_BOOST_DELTA = "boost_delta"      # degrees added by the Boost button
CONF_BOOST_MINUTES = "boost_minutes"  # how long a boost lasts
HOLD_MINUTES, BOOST_DELTA, BOOST_MINUTES = 30, 2.0, 60
SOURCES = {"auto": "Automatic", "ac": "Air conditioner", "gas": "Gas"}
CONF_GAS_METER = "gas_meter_sensor"          # yesterday's gas use in kWh (from your energy supplier's integration or a smart meter)
CONF_ELEC_METER = "electricity_meter_sensor"  # yesterday's electricity use in kWh
CONF_RAD_WATTS = "radiator_watts"   # per room: total radiator output at the standard rating (water 50 C above the room)
CONF_FLOW_TEMP = "flow_temp"       # boiler central heating flow temperature in C (from the boiler dial)
CONF_FLOW_DROP = "flow_drop"       # typical drop between flow and return in C
CONF_AC_PROFILES = "ac_profiles"  # per air conditioner: {entity_id: {cop_table, ac_draw_w, ac_power}}
CONF_AC_UNITS = "ac_units"  # climate entities that are air conditioners, never boiler thermostats
CONF_AC = "ac_climate"      # per room: which air conditioner heats it
SWAP_MINUTES = 15           # default minimum time between switching heating method
CONF_SWAP = "swap_minutes"
DEFAULT_COP_TABLE = "7: 4.5, 2: 3.8, -2: 3.3, -7: 2.8"
DEFAULTS = {
    CONF_FROST: 7.0, CONF_ON_DELAY: 30, CONF_MIN_ON: 180, CONF_MIN_OFF: 60, CONF_OFF_DELAY: 60, CONF_HEAT_START_GAP: 0.0, CONF_HEAT_STOP_GAP: 0.0, CONF_FLOW_TEMP: 74.0, CONF_FLOW_DROP: 20.0,
    CONF_MODE: MODE_COMBI,
    CONF_GAS_PRICE: 7.0, CONF_BOILER_EFF: 80, CONF_RATE_DAY: 28.0, CONF_RATE_NIGHT: 12.0,
    CONF_NIGHT_START: "00:30:00", CONF_NIGHT_END: "07:30:00", CONF_RATE_PEAK: 0.0, CONF_BATTERY_MAX_KW: 0.0, CONF_AC_DRAW_W: 1000, CONF_PEAK_START: "16:00:00", CONF_PEAK_END: "19:00:00", CONF_COP_TABLE: DEFAULT_COP_TABLE,
    CONF_BATTERY: False, CONF_BATTERY_RT: 90, CONF_BATTERY_RESERVE: 20, CONF_SWAP: SWAP_MINUTES,
}
SIGNAL_UPDATE = f"{DOMAIN}_update"
GUARD_SECONDS = 15

LEAD_STALE_SECONDS = 7200  # a room sensor silent for longer than this no longer leads the room
