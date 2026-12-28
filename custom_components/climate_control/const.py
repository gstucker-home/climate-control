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
DEFAULTS = {CONF_FROST: 7.0, CONF_MIN_ON: 3, CONF_MIN_OFF: 1, CONF_OFF_DELAY: 1}
SIGNAL_UPDATE = f"{DOMAIN}_update"
GUARD_SECONDS = 15
