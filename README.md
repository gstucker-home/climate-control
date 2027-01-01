# Climate Control for Home Assistant

**Climate Control**: room-by-room heating for Home Assistant, where every room is a Home Assistant area. Optional air conditioning with a cost-based choice of gas or air conditioner, usage figures and graphs, and a sidebar panel that works on a phone.

| Folder | What it is |
|---|---|
| `custom_components/climate_control/` | **Climate Control**: a room-by-room heating integration with a sidebar panel. See its README for install steps. |
| Energy Advisor | Optional companion integration that supplies prices, solar and battery figures. It lives in its own repository: https://github.com/gstucker-home/energy-advisor |
| `dev/climate_sim/` | A simulated thermostat and air conditioner test rig for trying Climate Control without hardware. Not installed by HACS. |
| `tools/` | `ha_backup.py` (backs up automations, helpers and dashboards), `install.py` (installs Climate Control into a config folder) and `build_release.py` (checks the code and builds the release zip). |
| `tests/` | `test_pure.py`: tests for the cost, schedule and usage maths. Run `python tests/test_pure.py`. |

## Installing Climate Control

Step-by-step instructions are in [INSTALL.md](INSTALL.md). The short version: add this repository to HACS as a custom Integration, download Climate Control, restart, then add the integration. A description of how it works is in `custom_components/climate_control/README.md`.

`hacs.json` at the top lets HACS install it from this repository.

## Not in the repository

Backup snapshots and any recovery keys or tokens are excluded by `.gitignore`.
