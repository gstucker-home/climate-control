# Installing Climate Control: step by step

Climate Control gives you a dial, a weekly schedule and a status table for every room, and it switches your boiler when any room needs heat.

You need: Home Assistant running, your radiator valves or thermostats already added to it, and a free GitHub account.

---

## Part 1: Get your devices and rooms ready in Home Assistant

Climate Control uses what Home Assistant already knows. Set this up first.

### 1. Add your thermostats or radiator valves

Add them the normal way for their brand (Zigbee, Wiser, Tado, Sonoff and so on). Each one must show up in Home Assistant as a **thermostat** (a "climate" entity, with a target temperature). Check in **Settings, Devices & services, Entities**: search for `climate.`

### 2. Make your rooms (areas)

1. Go to **Settings, Areas, labels & zones**.
2. Click **Create area**, and add one for each room (Living Room, Bedroom and so on).

### 3. Put each thermostat in its room

1. Go to **Settings, Devices & services, Devices**.
2. Click a thermostat or valve.
3. Click the **pencil icon** at the top right.
4. Set **Area** to its room, then click **Update**.

Do this for every thermostat and valve. If a room has a wall thermostat and a separate radiator valve, give both the same area. They will share one room in Climate Control.

### 4. Floors (optional)

If you have more than one level, add floors. Without floors the rooms still work, they are just not grouped.

1. In **Settings, Areas, labels & zones**, click **Create floor**.
2. Name it (Ground Floor, First Floor and so on) and set its level.
3. Open each room, click the pencil, and choose its **Floor**.

---

## Part 2: Get a boiler switch ready

Climate Control needs one switch to turn your boiler on and off. This is your **boiler controller**, such as a Shelly relay wired to the boiler's heating-call input.

**If you already have that switch in Home Assistant, skip to Part 3.**

**No boiler switch yet?** If you have not wired in a real relay, or you want to try the system first, make a pretend switch that does nothing physical:

1. Go to **Settings, Devices & services, Helpers**.
2. Click **Create helper**, then **Template**, then **Switch**.
3. Name it `Boiler (simulated)` and click **Submit**.

You can then choose it as the boiler switch in Part 4. To change to a real switch later, click the **gear icon** on the Climate Control entry (Settings, Devices & services, Climate Control) and choose **Boiler settings**.

---

## Part 3: Install Climate Control from GitHub

Home Assistant has an app store called the **Marketplace** (also known as HACS). You add this project to it once.

1. In the sidebar, click **Marketplace**. (On older Home Assistant versions with no Marketplace, install HACS first from https://hacs.xyz and sign in with GitHub.)
2. Read the warning, tick **I understand the risks and agree**, then click **Continue**.
3. Near the search box at the top is a small link icon. Click it. If you cannot see it, click the three dots and look for **Custom repositories**.
4. Paste this address:

   `https://github.com/gstucker-home/climate-control`

5. Set the type to **Integration**, then click **Add**.
6. In the Marketplace search box, type `gstucker`. (Searching for "Climate Control" will not find it.)
7. Click **Climate Control**, then **Download**. Pick the latest version if it asks.
8. Restart Home Assistant when it asks. You can also do it from **Settings, System**, then the power icon at the top right.

### Not using HACS? Use the installer

Download `climate_control-<version>.zip` from the repository's Releases page and unzip it. Then run the installer with the path to your Home Assistant **config folder** (the one that contains `configuration.yaml`):

`python install.py \\homeassistant\config`

(Use the Samba share, or `/config`, or wherever your config lives.) It copies Climate Control in, backs up any older version first, and keeps your rooms, schedules and history. Restart Home Assistant afterwards, then carry on from Part 4.

---

## Part 3b: Energy Advisor (optional, recommended with air conditioning)

If you have an air conditioner, solar panels or a home battery, install **Energy Advisor** the same way as Part 3, using this address:

`https://github.com/gstucker-home/energy-advisor`

Add it in the Marketplace, download it, restart, then go to **Settings, Devices & services, Add integration, Energy Advisor**. It looks for your energy supplier and inverter integrations and offers to use what it finds. Do this before Part 4 so Climate Control sees it. If you skip it, Climate Control asks for your prices itself in Part 4.

## Part 4: Set up Climate Control

1. Go to **Settings, Devices & services**, click **Add integration**, search for **Climate Control** and pick it.
2. A form asks for the following:
   - **Boiler switch**: this is the switch that turns your boiler on and off, such as a Shelly relay wired to the boiler's heating-call input. **This is your boiler controller.** Climate Control will switch it on when any room needs heat, and off when none do.
   - **Frost protection temperature**: the temperature rooms are held at when you use Away mode.
   - **Minimum on time, minimum off time, off delay**: leave the defaults unless you know you need to change them. They stop the boiler switching on and off too often.
3. Click **Submit**. If you chose boiler and air conditioning, setup then asks for your electricity and gas prices (the values shown are only examples, so enter your own tariff). If Energy Advisor from Part 3b is installed, it asks only for the boiler efficiency, because Energy Advisor supplies the prices, your home battery if you have one, and your air conditioners and their efficiency. Every one of these can be changed later from the gear icon.
4. **Energy usage sensors (optional):** pick the sensors from your energy supplier's integration (or a smart meter) that report yesterday's gas and electricity use in kWh. Leave them empty if you have none.
5. **Rooms:** there is nothing to add. Every Home Assistant area that has a thermostat in it is a room. Schedules always start empty and are yours to set.
6. A box may ask you to **name and assign** the "Climate Control" device. This is only Climate Control's own entry in Home Assistant, so click **Skip and finish**.

---

## Part 5: Check your rooms

Rooms come from your Home Assistant areas (Part 1), so there is no list to build. If a thermostat is missing from the Control tab, it is not in an area yet: the Settings tab lists such thermostats and lets you choose an area for each.

1. Go to **Settings, Devices & services**, then **Climate Control**.
2. Click the **gear icon** on the Climate Control entry. (There is no button called "Configure".)
3. Choose **Radiator thermostats** to set a radiator size (used for the gas estimate; a room with several radiators adds them up), or an optional room temperature sensor, for one thermostat at a time.
4. To move a thermostat to another room, change its area in Home Assistant. Climate Control follows.
5. Some valves (such as the Sonoff TRVZB) can use a separate room temperature sensor: set it on that thermostat under **Radiator thermostats**.

---

## Part 6: Use it

Open **Climate Control** in the sidebar. It has these tabs:

- **Control**: a dial for each room, grouped by floor. The **Enabled** button turns a room on or off. The **Away mode** switch at the top holds every room at the frost temperature.
- **Schedules**: pick a room, then add temperature steps for each day. Each step runs until the next one. You can copy a schedule to other rooms. A schedule only controls a room once its **Use HA schedule** switch is on.
- **Usage** and **Graphs**: see below.
- **Status**: temperature, target, mode, battery and signal for every room. Click a room name for its settings.
- **Settings**: the boiler settings, and a **Rescan** button.

### Usage and Graphs

- **Usage**: boiler hours, starts and average run, every boiler call with the room temperatures at the start and end and any overrun, estimated heat and gas per room, and (with air conditioners) their electricity, cost and saving against gas. For the gas figures, enter each radiator's **output (W)** under Radiator thermostats, and set the boiler flow temperature and efficiency in Settings.
- **Graphs**: a bar chart of every room for Today, 7 days or Month (gas kWh, gas cost, hours called, or gas against air conditioner cost). **Example data** shows what it will look like before you have history.
- Daily totals are also available as Home Assistant sensors (boiler on-time, starts, gas estimate, per-room gas, air conditioner electricity, cost and saving) for your own dashboards.
- Optional: give Climate Control your energy supplier's previous-day gas and electricity sensors (Configure, Energy usage sensors) and it learns how much gas each boiler hour uses.

### Air conditioning (optional)

If a room has an air conditioner, turn on **Air conditioning** in the options menu and put the air conditioner in the same Home Assistant area as the room it heats (Climate Control finds it by its area). Each air conditioner's details step (COP and typical draw) also takes an optional power sensor, such as a Shelly EM channel, so the measured watts replace the typical draw. Set your electricity and gas prices in **Electricity and gas prices**. Climate Control then picks the cheapest of gas or the air conditioner for each room, can run the whole house in **Cooling** mode, and shows the Heating source for each room (Automatic, Air conditioner or Gas). Change a temperature by hand and it is held until the next schedule step; the room's pop-out also has Boost and Cancel overrides for every room.

### Adding a thermostat later

1. Add the new thermostat to Home Assistant and give it an area (Part 1).
2. Open **Climate Control**, then the **Settings** tab, and click **Rescan**.
3. The new thermostat joins the room (area) it is in. If it is in no area, it is listed on the Settings tab: choose its area there.

---

## If something goes wrong

- **Cannot find "Climate Control" in the Marketplace:** search for `gstucker`, not "Climate Control".
- **A room is missing:** its thermostat has no area, or it is not a "climate" entity. Fix it in Part 1, then press **Rescan**.
- **The boiler does not fire:** check the boiler switch under **Boiler settings**, and that at least one room is calling for heat (Status tab, Action row).

Please report problems at https://github.com/gstucker-home/climate-control/issues
