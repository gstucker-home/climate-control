"""Check Climate Control and build a release zip in dist/.

Usage:  python tools/build_release.py            (build with the manifest's version)
Checks first: every Python file compiles, every JSON file parses, translations cover the config flow,
the panel script parses (needs node, skipped if missing), the logic tests pass, the version is set.
The zip holds the climate_control folder, install.py and INSTALL.md, so it can be unpacked anywhere and installed with install.py."""
import ast, json, os, re, shutil, subprocess, sys, zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
COMP = os.path.join(ROOT, "custom_components", "climate_control")
problems = []


def check(ok, msg):
    print(("  ok   " if ok else "  FAIL ") + msg)
    if not ok: problems.append(msg)


print("Checking...")
for dp, dn, fn in os.walk(COMP):
    dn[:] = [d for d in dn if d != "__pycache__"]
    for f in fn:
        p = os.path.join(dp, f)
        if f.endswith(".py"):
            try: ast.parse(open(p, encoding="utf-8").read(), p)
            except SyntaxError as e: check(False, f"{f} has a syntax error: {e}")
        elif f.endswith(".json"):
            try: json.load(open(p, encoding="utf-8"))
            except ValueError as e: check(False, f"{f} is not valid JSON: {e}")
check(not problems, "all Python and JSON files are valid")

man = json.load(open(os.path.join(COMP, "manifest.json"), encoding="utf-8"))
ver = man.get("version", "")
check(bool(re.fullmatch(r"\d+\.\d+\.\d+", ver)), f"manifest version is {ver!r}")
for need in ("config_flow", "domain", "name"):
    check(need in man, f"manifest has {need}")

tr = json.load(open(os.path.join(COMP, "translations", "en.json"), encoding="utf-8"))
flow = open(os.path.join(COMP, "config_flow.py"), encoding="utf-8").read()
steps = set(re.findall(r"async def async_step_(\w+)", flow)) - {"init", "user"}
have = set(tr.get("options", {}).get("step", {})) | set(tr.get("config", {}).get("step", {}))
missing = sorted(s for s in steps if s not in have and s not in ("menu",))
check(not missing, "every config flow step has a translation" + (f" (missing: {', '.join(missing)})" if missing else ""))
check(os.path.isfile(os.path.join(COMP, "frontend", "climate-control-panel.js")), "panel script is present")
check(not re.search(r"octopus", open(os.path.join(COMP, "frontend", "climate-control-panel.js"), encoding="utf-8").read(), re.I), "panel wording is supplier-neutral")
if shutil.which("node"):
    r = subprocess.run(["node", "--check", os.path.join(COMP, "frontend", "climate-control-panel.js")], capture_output=True, text=True)
    check(r.returncode == 0, "panel script parses" + ("" if r.returncode == 0 else ": " + r.stderr[:200]))
r = subprocess.run([sys.executable, os.path.join(ROOT, "tests", "test_pure.py")], capture_output=True, text=True)
check(r.returncode == 0, "logic tests pass" + ("" if r.returncode == 0 else ": " + (r.stdout + r.stderr)[-300:]))
init = open(os.path.join(COMP, "__init__.py"), encoding="utf-8").read()
check("dev/climate_sim" not in init and "climate_sim" not in init, "no test-rig references in the integration")

if problems:
    print(f"\n{len(problems)} problem(s). No release built."); sys.exit(1)

out_dir = os.path.join(ROOT, "dist"); os.makedirs(out_dir, exist_ok=True)
out = os.path.join(out_dir, f"climate_control-{ver}.zip")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for dp, dn, fn in os.walk(COMP):
        dn[:] = [d for d in dn if d != "__pycache__"]
        for f in fn:
            p = os.path.join(dp, f)
            z.write(p, os.path.join("climate_control", os.path.relpath(p, COMP)))
    z.write(os.path.join(ROOT, "tools", "install.py"), "install.py")
    z.write(os.path.join(ROOT, "INSTALL.md"), "INSTALL.md")
print(f"\nBuilt {out} ({os.path.getsize(out) // 1024} KB)")
