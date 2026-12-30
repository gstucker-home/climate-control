"""Install or update Climate Control on a Home Assistant config folder.

Usage:
    python install.py <path to your Home Assistant config folder>

The config folder is the one that contains configuration.yaml, for example
\\\\homeassistant\\config (Samba share), /config, or ~/.homeassistant.
Works from a release zip (a climate_control folder next to this file) or from the repository.
Any existing install is backed up first. Home Assistant must be restarted afterwards."""
import datetime, json, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP = {"__pycache__"}


def find_source():
    for p in (os.path.join(HERE, "climate_control"), os.path.join(HERE, "..", "custom_components", "climate_control")):
        if os.path.isfile(os.path.join(p, "manifest.json")):
            return os.path.abspath(p)
    sys.exit("Cannot find the climate_control folder next to this script.")


def version(folder):
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            return json.load(f).get("version", "?")
    except (OSError, ValueError):
        return None


def main(argv):
    if len(argv) != 2 or argv[1] in ("-h", "--help"):
        print(__doc__); return 2
    cfg = os.path.abspath(argv[1])
    if not os.path.isdir(cfg):
        print(f"Not a folder: {cfg}"); return 1
    if not any(os.path.exists(os.path.join(cfg, n)) for n in ("configuration.yaml", ".storage", "home-assistant.log")):
        print(f"{cfg} does not look like a Home Assistant config folder (no configuration.yaml or .storage). Check the path."); return 1
    src = find_source()
    dest = os.path.join(cfg, "custom_components", "climate_control")
    old = version(dest)
    if old is not None:
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = os.path.join(cfg, f"climate_control_backup_{stamp}")  # outside custom_components: Home Assistant imports every folder in there
        shutil.copytree(dest, backup, ignore=shutil.ignore_patterns(*SKIP))
        shutil.rmtree(dest)
        print(f"Existing version {old} backed up to {backup}")
        print("Delete that backup folder once the new version is working. It sits next to configuration.yaml, not inside custom_components, because Home Assistant tries to load every folder in there.")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns(*SKIP))
    new = version(dest)
    files = sum(len(f) for _, _, f in os.walk(dest))
    print(f"Installed Climate Control {new} ({files} files) to {dest}")
    print("\nNext:\n  1. Restart Home Assistant (Settings, System, power icon, Restart).")
    print("  2. First install: Settings, Devices & services, Add integration, Climate Control.")
    print("     Update: nothing more to do; your rooms, schedules and history are kept.")
    print("  3. Hard-refresh the browser (Ctrl+F5) so the Climate Control panel reloads.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
