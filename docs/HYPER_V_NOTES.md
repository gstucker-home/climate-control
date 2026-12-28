# Hyper-V Notes

The files in `C:\Temp\HOME_ASSISTANT` indicate this project is using Home Assistant OS in Hyper-V rather than Docker.

This host is an ARM64 Windows machine, so the `haos_generic-aarch64` image is appropriate.

Expected VM storage files include:

- `HA_ARM64_LIVE.vhdx`
- `HA_ARM64_LIVE_*.avhdx`
- `haos_generic-aarch64-18.2.vmdk`

Do not delete or move these while the VM is running.

## Clean Shutdown

Use the Home Assistant UI when possible:

1. Settings > System > Hardware.
2. Open the three-dot menu.
3. Choose Shut down system.

If the UI is unavailable, use Hyper-V Manager to shut down the VM.

## First Troubleshooting Checks

If the browser does not open Home Assistant:

1. Confirm the VM is running.
2. Check the VM console for the IP address.
3. Try `http://<ip-address>:8123`.
4. Confirm the VM network adapter is connected to the right virtual switch.
5. Restart the VM after any network switch changes.

## Current Working URLs

Detected on 10 August 2026:

```text
Home Assistant UI:       http://homeassistant.local/
Home Assistant Observer: http://homeassistant.local:4357/
```

The observer reports the Supervisor as connected, supported, and healthy.
