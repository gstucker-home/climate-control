# HomeAssistant

My Home Assistant projects (private repository).

| Folder | What it is |
|---|---|
| `custom_components/climate_control/` | **Climate Control**: a room-by-room heating integration with a sidebar panel. See its README for install steps. |
| `tools/` | Helper scripts: `ha_backup.py` (backs up automations, helpers and dashboards from a running Home Assistant) and Windows PowerShell scripts for the Hyper-V test VM. |
| `docs/` | Setup notes. |

## Installing Climate Control

Copy `custom_components/climate_control/` into `config/custom_components/` on your Home Assistant, restart, then add the integration. Full steps are in `custom_components/climate_control/README.md`.

`hacs.json` at the top lets HACS install it from this repository.

## Not in the repository

VM disk images, backup snapshots and any recovery keys or tokens are excluded by `.gitignore`.
