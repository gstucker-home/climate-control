"""Back up the Climate control setup from Home Assistant into a dated folder.

Usage (PowerShell):
    $env:HA_TOKEN = "<long-lived access token>"   # Profile > Security > Long-lived tokens
    python ha_backup.py                            # optional: HA_URL=http://homeassistant.local:8123

Saves: dashboard, dashboard list, custom card sources (decoded JS), resources,
automations (climate/boiler), schedules, helpers and their current values.
Restore with ha_restore.py (same token).
"""
import asyncio, base64, json, os, re, sys, time, urllib.request, urllib.parse
import websockets

URL = os.environ.get("HA_URL", "http://homeassistant.local:8123").rstrip("/")
TOKEN = os.environ["HA_TOKEN"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "snapshots", time.strftime("%Y-%m-%d_%H%M%S"))
os.makedirs(OUT, exist_ok=True)


def save(name, data):
    p = os.path.join(OUT, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False))
    print("saved", name)


def rest(path):
    r = urllib.request.Request(URL + path, headers={"Authorization": "Bearer " + TOKEN})
    return json.load(urllib.request.urlopen(r))


async def main():
    ws_url = URL.replace("http", "ws", 1) + "/api/websocket"
    async with websockets.connect(ws_url, max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": TOKEN}))
        assert json.loads(await ws.recv())["type"] == "auth_ok", "auth failed"
        n = 0

        async def call(**m):
            nonlocal n
            n += 1
            await ws.send(json.dumps({"id": n, **m}))
            while True:
                r = json.loads(await ws.recv())
                if r.get("id") == n:
                    if not r.get("success"):
                        raise RuntimeError(r.get("error"))
                    return r["result"]

        dashboards = await call(type="lovelace/dashboards/list")
        save("dashboards_list.json", dashboards)
        for d in dashboards:
            save(f"dashboard_{d['url_path']}.json", await call(type="lovelace/config", url_path=d["url_path"], force=True))
        res = await call(type="lovelace/resources")
        save("lovelace_resources.json", res)
        for r in res:
            if r["url"].startswith("data:text/javascript;base64,"):
                js = base64.b64decode(r["url"].split(",", 1)[1]).decode()
                m = re.search(r"customElements\.define\('([^']+)'", js)
                save(f"card_{m.group(1) if m else r['id']}.js", js)
        save("schedules.json", await call(type="schedule/list"))
        save("input_boolean.json", await call(type="input_boolean/list"))
        save("input_number.json", await call(type="input_number/list"))
        states = rest("/api/states")
        save("helper_values.json", {s["entity_id"]: s["state"] for s in states if re.match(r"(input_boolean|input_number)\.", s["entity_id"])})
        auts = {}
        for s in states:
            if s["entity_id"].startswith("automation.") and re.search(r"climate|boiler", s["entity_id"] + s["attributes"].get("friendly_name", ""), re.I):
                aid = s["attributes"].get("id")
                if aid:
                    auts[aid] = rest("/api/config/automation/config/" + urllib.parse.quote(aid))
        save("automations.json", auts)
    print("\nDone ->", OUT)


asyncio.run(main())
