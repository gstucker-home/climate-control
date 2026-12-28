# Home Assistant OS Setup Before Adding Devices

Use this checklist after the Home Assistant OS VM boots, but before pairing lights, plugs, sensors, speakers, or other devices.

## First Launch

1. Start the Home Assistant VM in Hyper-V.
2. Wait for the console to show the Home Assistant URL.
3. Open Home Assistant from a browser.

   Current detected URL:

   ```text
   http://homeassistant.local/
   ```

   You can also run:

   ```powershell
   .\Open-HomeAssistant.ps1
   ```

   Usual Home Assistant name-based URL:

   ```text
   http://homeassistant.local:8123
   ```

   If that does not resolve, use the IP address shown in the VM console:

   ```text
   http://<home-assistant-ip>:8123
   ```

   On this Hyper-V setup, the UI is currently responding on port `80`, so `http://<home-assistant-ip>/` is the working format.

4. Create the owner account.
5. Set the home name, location, time zone, unit system, and currency.

Recommended values:

- Time zone: `Europe/London`
- Unit system: `Metric`
- Currency: `GBP`

## Network

Before adding devices, make Home Assistant easy to find on the network.

1. In your router, reserve the VM IP address with DHCP reservation.
2. Confirm the VM keeps the same IP after a restart.
3. Confirm you can open Home Assistant from another device on the same network.
4. Do not expose Home Assistant to the internet yet.

## Core Settings

In Home Assistant, review:

- Settings > System > General
- Settings > System > Network
- Settings > System > Updates
- Settings > People
- Settings > Areas, labels & zones

Create your main areas before adding devices, for example:

- Living Room
- Kitchen
- Bedroom
- Hallway
- Garden
- Garage

## Backups

Create a clean baseline backup before adding integrations.

1. Go to Settings > System > Backups.
2. Create a manual backup.
3. Name it `Clean install before devices`.
4. Download a copy somewhere outside the VM.

## Users

Set up users before onboarding devices.

1. Keep one owner/admin account.
2. Add normal user accounts for household members.
3. Install the Home Assistant mobile app on each phone.
4. Sign in from the mobile app, but wait before enabling device-specific automations.

## Updates

Before adding devices:

1. Apply Home Assistant OS updates.
2. Apply Home Assistant Core updates.
3. Apply Supervisor updates.
4. Restart and confirm the UI loads normally.
5. Create another backup if updates were applied.

## Add-ons To Consider First

Install only the basics before devices:

- File editor or Studio Code Server
- Terminal & SSH
- Samba share, if you want easy Windows file access

Avoid installing lots of integrations until the baseline setup is backed up and stable.

## Ready For Devices

You are ready to add devices when:

- Home Assistant opens reliably from its reserved IP.
- The owner account and household users are created.
- Areas are created.
- Updates are applied.
- A clean backup exists and has been downloaded.
- You know how to shut down and restart the VM cleanly.

## Checking it is running

Run `tools\Check-HomeAssistant.ps1 -Address <your-ha-address>` to check that Home Assistant and the Observer respond.
