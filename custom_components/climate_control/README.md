# Climate Control for Home Assistant

Room-by-room heating control for Home Assistant. It adds a **Climate Control** sidebar panel with:

- **Control**: a dial and an Enabled switch per room, grouped by your Home Assistant floors, plus an Away (frost protection) switch.
- **Schedules**: a weekly schedule per room, with copy to other rooms.
- **Status**: temperature, target, mode, battery and signal for every room and its devices.
- **Settings**: boiler settings and a Rescan button for new thermostats.

It switches your boiler relay (for example a Shelly) when any thermostat in any room is calling for heat, with minimum on/off times and an off delay.

Nothing is tied to particular devices or room names. You choose your own.

## Install

1. Copy the `climate_control` folder into your Home Assistant `config/custom_components/` folder, so you have `config/custom_components/climate_control/manifest.json`. (A Samba or SSH add-on makes this easy.)
2. Restart Home Assistant.
3. Go to **Settings, Devices & services, Add integration**, search for **Climate Control** and pick it.
4. Choose your **boiler switch** (the relay that fires the boiler), the frost temperature and the timings. You can change these later.
5. Click the **gear icon** on the Climate Control entry (Settings, Devices & services, Climate Control). Choose **Add all my thermostats** to make a room for each thermostat, grouped by Home Assistant area. Or choose **Add a room** to pick thermostats yourself.
6. Open **Climate Control** in the sidebar.

On the naming step at the end of setup you can click **Skip and finish**.

## Rooms and thermostats

- A room can hold several thermostats, for example a wall thermostat and a radiator valve. Schedules and Away mode apply to all of them, and the boiler is called if any of them is heating.
- An optional room temperature sensor can be set per room. It is sent to radiator valves that accept an outside reading (such as the Sonoff TRVZB).
- Rooms take their floor from the Home Assistant area of their thermostat.
- Add a thermostat to Home Assistant later, then open **Settings** in the panel and press **Rescan**.
- Devices in an area with no thermostat (for example a Wiser valve) appear on the Status tab as view only.

## Away mode

Away turns every room off and holds each thermostat at the frost temperature. The boiler fires only if a room falls close to the frost temperature. Turning Away off restores the previous settings.

## Energy prices: Energy Advisor (optional)

For the cost-based choice between gas and an air conditioner, Climate Control needs your electricity and gas prices, and, if you have solar or a battery, how much of that power is spare. It can get these two ways:

- **From Energy Advisor (recommended).** [Energy Advisor](https://github.com/gstucker-home/energy-advisor) is a separate, information-only integration that reads your supplier, solar and battery sensors. If it is installed and answering, Climate Control uses it for all energy data and only asks for the boiler efficiency.
- **From the settings typed here.** With no Energy Advisor, Climate Control uses the tariff, gas price and battery details you type in its own Energy settings, as in version 2. If Energy Advisor is installed but stops answering, it uses the grid price until it answers again.

Nothing else changes: Energy Advisor never switches anything, and Climate Control works without it.

## Notes

- Climate Control controls the boiler switch you choose. Make sure only one system (this or your old hub) is controlling the boiler at a time.
- Tested with Wiser (via the Home Assistant Wiser integration) and Sonoff TRVZB (via ZHA).

## Author

https://github.com/gstucker-home/climate-control
