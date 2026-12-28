"""Constants for Climate Control."""
DOMAIN = "climate_control"
CONF_BOILER = "boiler_switch"
CONF_FROST = "frost_temp"
CONF_MIN_ON = "min_on_minutes"
CONF_MIN_OFF = "min_off_minutes"
CONF_OFF_DELAY = "off_delay_minutes"
CONF_ROOMS = "rooms"
CONF_ROOM_NAME = "name"
CONF_CLIMATE = "climate_entity"  # legacy single thermostat
CONF_CLIMATES = "climates"
CONF_SENSOR = "temp_sensor"
CONF_MODE = "heating_mode"
MODE_COMBI = "combi"
MODE_COMBI_AC = "combi_ac"
CONF_GAS_PRICE = "gas_price"          # pence per kWh of gas
CONF_BOILER_EFF = "boiler_efficiency"  # percent
CONF_RATE_DAY = "rate_day"            # pence per kWh
CONF_RATE_NIGHT = "rate_night"        # pence per kWh
CONF_NIGHT_START = "night_start"
CONF_NIGHT_END = "night_end"
CONF_OUTSIDE = "outside_sensor"
CONF_COP_TABLE = "cop_table"
CONF_BATTERY = "battery_enabled"
CONF_BATTERY_SOC = "battery_soc"
CONF_BATTERY_RT = "battery_roundtrip"  # percent
CONF_BATTERY_RESERVE = "battery_reserve"  # percent
CONF_AC_UNITS = "ac_units"  # climate entities that are air conditioners, never boiler thermostats
CONF_AC = "ac_climate"      # per room: which air conditioner heats it
SWAP_MINUTES = 15           # default minimum time between switching heating method
CONF_SWAP = "swap_minutes"
CONF_COOL = "cool_above"    # per room: cool with the air conditioner above this temperature (optional)
COOL_START = 1.0            # start cooling this many degrees above the limit, stop once back at it
DEFAULT_COP_TABLE = "7: 4.5, 2: 3.8, -2: 3.3, -7: 2.8"
DEFAULTS = {
    CONF_FROST: 7.0, CONF_MIN_ON: 3, CONF_MIN_OFF: 1, CONF_OFF_DELAY: 1,
    CONF_MODE: MODE_COMBI,
    CONF_GAS_PRICE: 7.0, CONF_BOILER_EFF: 80, CONF_RATE_DAY: 28.0, CONF_RATE_NIGHT: 12.0,
    CONF_NIGHT_START: "00:30:00", CONF_NIGHT_END: "07:30:00", CONF_COP_TABLE: DEFAULT_COP_TABLE,
    CONF_BATTERY: False, CONF_BATTERY_RT: 90, CONF_BATTERY_RESERVE: 20, CONF_SWAP: SWAP_MINUTES,
}
SIGNAL_UPDATE = f"{DOMAIN}_update"
GUARD_SECONDS = 15
