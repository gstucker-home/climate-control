# Climate Control for Home Assistant

Room-by-room heating control for Home Assistant, with optional air conditioning and a cost-based choice between gas and electricity. It adds a **Climate Control** sidebar panel (it also works on a phone) and switches your boiler relay (for example a Shelly) when any thermostat in any room is calling for heat, with minimum on and off times and an off delay.

Nothing is tied to particular devices, brands or room names.

## The panel

- **Control**: a dial and an Enabled switch for every room, grouped by your Home Assistant floors, with an Away (frost protection) switch, Boost, Advance and Cancel overrides, and the heating or cooling call rows. Click a room for its pop-out.
- **Schedules**: a weekly schedule per room, with copy to other rooms.
- **Status**: temperature, target, mode, battery and signal for every room and its devices.
- **Usage** and **Graphs**: boiler hours, starts and calls, estimated gas per room, air conditioner electricity, cost and saving, and bar charts by room.
- **Settings**: every setting lives here, in sections that each have their own Save (boiler, manual changes, radiator thermostats, meters, air conditioning, energy prices, battery).

## Rooms and thermostats

- **Rooms are Home Assistant areas.** Every area that has a thermostat (a `climate` entity, directly or through its device) is a room. Put a thermostat in an area and the room appears; change its area and it moves. Floors come from the area's floor.
- A room can hold several thermostats, for example a wall thermostat and a radiator valve. The card is titled with the area name and shows one small dial per thermostat. Schedules and Away mode apply to all of them, and the boiler is called if any of them is heating. A manual change on one thermostat in such a room holds only that thermostat; Boost adds to each one's own target.
- Per thermostat you can set the radiator's output in watts (used for the gas estimate), an optional room temperature sensor (sent to valves that accept one, such as the Sonoff TRVZB), and whether it **counts towards boiler calls**. Turned off, it stays on its schedule but is left out of boiler demand, calls and gas figures.
- **A room sensor is in charge (3.4.0).** In a room with a room temperature sensor, Use HA schedule on and a reading under two hours old, the sensor decides whether the room needs heat (below the schedule or hold target starts a call; reaching it ends it), and the boiler call follows that. Every valve is always sent the room's real target. While the room wants heat, valves that accept an outside reading (such as the Sonoff TRVZB) are fed a reading lower than the room's, enough to open them; once the room is at target they get the real reading and close, so their displayed current temperature is not a measurement. A manual change or boost on any thermostat in such a room holds the whole room. The room card shows "Room sensor (in charge)". If the sensor is missing or silent, each valve decides for itself again. On the Control tab such a room shows one room dial (the corrected room reading, the room target with plus and minus, and heating or idle) and a line per valve (open or closed, battery). A warning appears, in Settings and on the card, for any valve that exposes an opening threshold (for example the Sonoff temperature accuracy) larger than the start gap, with a button to set it to match.
- Thermostats with no area are listed on the Settings page, where you can choose an area for each.
- Devices in an area with no thermostat (for example a Wiser valve with no climate entity) appear on the Status tab as view only.

## Manual changes

Change a temperature by hand and it is held for the **manual override hold time** (30 minutes by default) or until the room's next schedule step, whichever comes first. On a thermostat that keeps its own programme (such as Wiser), the override is cancelled with the thermostat's own "cancel overrides". Boost adds a set number of degrees for a set time.

## Away mode

Away turns every room off and holds each thermostat at the frost temperature. The boiler fires only if a room falls close to the frost temperature. Turning Away off restores the previous settings.

## Air conditioning (optional)

Turn on air conditioning in Settings, tick the climate entities that are air conditioners, and put each one in the same Home Assistant area as the room it heats. Per unit you can give a coefficient of performance (COP) table by outside temperature, a typical electrical draw, and an optional power sensor (for example a Shelly EM channel) so the measured watts replace the typical draw. Pick an outside temperature sensor or weather entity. Climate Control then chooses the cheaper of gas or the air conditioner for each room (below the lowest outside temperature in the COP table it uses gas), can run the whole house in **Cooling** mode, and lets you force a room to Automatic, Air conditioner or Gas.

## Energy prices: Energy Advisor (optional)

For the cost-based choice, Climate Control needs your electricity and gas prices and, with solar or a battery, how much of that power is spare. It can get these two ways:

- **From Energy Advisor (recommended).** [Energy Advisor](https://github.com/gstucker-home/energy-advisor) is a separate, information-only integration that reads your supplier, solar and battery sensors. If it is installed and answering, Climate Control uses it for all energy data and only asks for the boiler efficiency.
- **From the settings typed here.** With no Energy Advisor, Climate Control uses the tariff, gas price and battery details you type in Settings. If Energy Advisor is installed but stops answering, it uses the grid price until it answers again.

Energy Advisor never switches anything, and Climate Control works without it.

## Install

Full steps are in [INSTALL.md](../../INSTALL.md). In short:

1. Add `https://github.com/gstucker-home/climate-control` to HACS as a custom **Integration** repository and download Climate Control, or copy this `climate_control` folder into `config/custom_components/`.
2. Restart Home Assistant.
3. Go to **Settings, Devices & services, Add integration** and pick **Climate Control**.
4. Choose your **boiler switch** (the relay that fires the boiler), the frost temperature and the timings, then your prices and energy sensors if you use air conditioning. All of it can be changed later on the Settings page.
5. Give your thermostats an area in Home Assistant, then open **Climate Control** in the sidebar.

On the naming step at the end of setup you can click **Skip and finish**.

## Notes

- Climate Control controls the boiler switch you choose. Make sure only one system (this or your old hub) is controlling the boiler at a time.
- Tested with Wiser (via the Home Assistant Wiser integration) and Sonoff TRVZB (via Zigbee2MQTT; ZHA works too).
- Python changes need a full Home Assistant restart. After an update, reload the browser page to get the new panel.

## Author

https://github.com/gstucker-home/climate-control
