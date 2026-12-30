# Climate Control for Home Assistant

Home Assistant projects, including **Climate Control**: room-by-room heating, with optional air conditioning, cost-based choice of gas or air conditioner, usage and graphs.

| Folder | What it is |
|---|---|
| `custom_components/climate_control/` | **Climate Control**: a room-by-room heating integration with a sidebar panel. See its README for install steps. |
| Energy Advisor | Optional companion integration that supplies prices, solar and battery figures. It lives in its own repository: https://github.com/gstucker-home/energy-advisor |
| `tools/` | `ha_backup.py` (backs up automations, helpers and dashboards), `install.py` (installs Climate Control into a config folder) and `build_release.py` (checks the code and builds the release zip). |
| `tests/` | `test_pure.py`: tests for the cost, schedule and usage maths. Run `python tests/test_pure.py`. |

## Installing Climate Control

Copy `custom_components/climate_control/` into `config/custom_components/` on your Home Assistant, restart, then add the integration. Full steps are in `custom_components/climate_control/README.md`.

Step-by-step instructions are in [INSTALL.md](INSTALL.md).

`hacs.json` at the top lets HACS install it from this repository.

## Not in the repository

Backup snapshots and any recovery keys or tokens are excluded by `.gitignore`.
