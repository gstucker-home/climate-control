/* Climate Control panel: Control, Schedules, Status, Settings. Everything is generated from the
   configured rooms; no device or room names are hard-coded. */
const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const DN = { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" };
const DOT = { g: "\u{1F7E2}", a: "\u{1F7E1}", r: "\u{1F534}", b: "\u{1F535}", o: "\u{1F7E0}", w: "\u26AA" };
const mins = (t) => { const p = String(t).split(":"); return +p[0] * 60 + +p[1]; };
const hhmm = (m) => String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
const hue = (t) => 220 - ((Math.max(5, Math.min(25, t)) - 5) / 20) * 200;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const cap = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

const FIELD_TIPS = {"gas_price": "What you pay for gas, in pence per kWh, from your gas tariff.", "boiler_efficiency": "How much of the gas energy your boiler turns into heat, as a percentage. Around 80% for an older boiler and 90% or more for a new condensing boiler.", "rate_day": "Your normal (daytime) electricity price in pence per kWh.", "rate_night": "Your cheap overnight electricity price in pence per kWh. It is also used to price energy from your battery, which charges overnight.", "night_start": "The time your cheap night rate begins.", "night_end": "The time your cheap night rate ends.", "rate_peak": "A higher price some tariffs charge at busy times (for example 4pm to 7pm), in pence per kWh. Leave at 0 if your tariff has no peak rate.", "peak_start": "The time the peak rate begins. Only used when a peak rate above 0 is set.", "peak_end": "The time the peak rate ends. Only used when a peak rate above 0 is set.", "battery_enabled": "Turn on if you have a home battery that charges at the cheap night rate. When it has charge, electricity from it counts at its cheaper price.", "battery_max_kw": "The most power the battery can deliver, in kW (check the battery or inverter rating). When it is already giving this much, extra load such as an air conditioner comes from the grid. 0 means do not limit.", "battery_roundtrip": "How much of the energy you put into the battery you get back out, as a percentage. Around 90% is typical.", "battery_reserve": "Do not count the battery as available when its charge is at or below this percentage, so it keeps some for the evening.", "ac_draw_w": "How much electricity this air conditioner draws while heating, in watts. Used to work out whether the battery can supply it. Replaced by the real measured figure once the unit has a power sensor and has run.", "swap_minutes": "After switching between gas and the air conditioner, wait at least this many minutes before switching back, so it does not flip back and forth.", "cop_table": "How efficiently this air conditioner heats at different outside temperatures: its COP (coefficient of performance), the kWh of heat it delivers for each kWh of electricity. Enter pairs of 'outside °C: COP', from the unit's datasheet or heating performance table (for example 7: 4.5, 2: 3.8, -7: 2.8). Do not use the seasonal SCOP figure, which is one average number. Colder than the lowest temperature listed, gas is used.", "battery_soc": "A sensor showing how full the battery is, as a percentage. Without it the battery cannot be taken into account.", "battery_power_sensor": "A sensor showing the battery's power in watts, positive while it is discharging into the house. Used to tell when the battery is already at its maximum output.", "outside_sensor": "A sensor or weather entity giving the outside temperature. The air conditioners' efficiency depends on it. A weather service works, or the air conditioner's own outdoor temperature.", "ac_units": "All your air conditioners, from any rooms. They are kept separate from the radiator thermostats and never switch the boiler on."};

function segments(steps, day) {
  const i = DAYS.indexOf(day);
  const list = (steps[day] || []).slice().sort((a, b) => mins(a.start) - mins(b.start));
  let temp = null;
  for (let k = 1; k <= 7 && temp === null; k++) {
    const p = steps[DAYS[(i - k + 7) % 7]] || [];
    if (p.length) temp = p[p.length - 1].temp;
  }
  const out = []; let cur = 0;
  list.forEach((s) => {
    const m = mins(s.start);
    if (m > cur && temp !== null) out.push({ from: cur, to: m, temp });
    cur = m; temp = s.temp;
  });
  if (temp !== null && cur < 1440) out.push({ from: cur, to: 1440, temp });
  return out;
}

const CSS = `
:host{display:block;height:100%;overflow:auto;background:var(--lovelace-background,var(--primary-background-color));color:var(--primary-text-color);font-family:var(--paper-font-body1_-_font-family,Roboto,sans-serif)}
.top{display:flex;align-items:center;gap:8px;padding:8px 12px;background:var(--app-header-background-color,var(--card-background-color));border-bottom:1px solid var(--divider-color);position:sticky;top:0;z-index:5;flex-wrap:wrap}
.top h1{font-size:18px;margin:0 12px 0 0;font-weight:500}
.tab{font:inherit;background:none;border:none;color:var(--secondary-text-color);padding:8px 12px;cursor:pointer;border-bottom:2px solid transparent}
.tab.on{color:var(--primary-color);border-bottom-color:var(--primary-color)}
.wrap{padding:12px;max-width:1500px;margin:0 auto}
.topgrid{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:start;margin:0 0 12px}.topgrid .card{margin-bottom:0}@media(max-width:560px){.topgrid{grid-template-columns:1fr}}
.card{background:var(--card-background-color);border-radius:12px;padding:12px 16px;margin-bottom:12px;box-shadow:var(--ha-card-box-shadow,none);border:1px solid var(--divider-color)}
.card h2{margin:0 0 8px;font-size:16px;font-weight:500}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:6px 0;border-bottom:1px solid var(--divider-color)}
.row:last-child{border-bottom:none}
.sub{font-size:12px;color:var(--secondary-text-color)}
.banner{background:var(--warning-color,#ffa600);color:#000;border-radius:12px;padding:10px 16px;margin-bottom:12px}
[hidden]{display:none!important}.ctlwrap{margin:0 auto;max-width:100%}.rooms{display:flex;flex-wrap:wrap;justify-content:center;gap:12px;box-sizing:border-box;border:1px solid var(--divider-color);border-radius:14px;padding:12px;margin-bottom:12px}.rooms>*{box-sizing:border-box;flex:0 0 230px;min-width:0;margin-bottom:0}
.room{position:relative}.room .ctl{padding:0}.room.led .dialwrap,.room.led .extras{display:none}.rdialbox{text-align:center;padding:6px 4px;font-size:13px}.room:not(.led) .rdial{display:none}
.tabsel,.mini{display:none}.mb{font:inherit;font-size:22px;line-height:1;background:none;border:none;color:var(--primary-text-color);cursor:pointer;min-width:44px;min-height:44px}
.modal{position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.6);display:flex;align-items:center;justify-content:center}.mbox{background:var(--card-background-color,#1c1c1c);border-radius:12px;padding:14px;width:min(420px,92vw);max-height:90vh;overflow:auto}.dialwrap{position:relative}.dialov{position:absolute;inset:0;z-index:3;cursor:pointer}.lockov{display:none;position:absolute;inset:0;z-index:4;cursor:not-allowed;background:rgba(0,0,0,.0)}
.locked .lockov{display:block}.locked .ctl{opacity:.5;filter:grayscale(.5)}
.lk{display:none;position:absolute;top:8px;left:10px;z-index:5}.locked .lk{display:block}
.bt{font:inherit;cursor:pointer;border-radius:10px;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:var(--primary-text-color);padding:8px 14px}
.bt.on{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
.en{width:100%;margin-top:8px}
.sw{width:46px;height:26px;border-radius:13px;border:none;background:#666;position:relative;cursor:pointer;flex:none}
.sw.on{background:var(--primary-color)}.sw:after{content:"";position:absolute;top:3px;left:3px;width:20px;height:20px;border-radius:50%;background:#fff;transition:left .15s}.sw.on:after{left:23px}
table{border-collapse:collapse;width:100%}
th,td{border:1px solid var(--divider-color);padding:5px 6px;text-align:center;font-size:13px}td{white-space:nowrap}td:first-child{text-align:left;color:var(--secondary-text-color)}
th button{font:inherit;font-weight:600;color:var(--primary-color);background:none;border:none;cursor:pointer;text-decoration:underline dotted}
.na{color:var(--disabled-text-color,#777)}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:10px}
.chip{font:inherit;border-radius:16px;border:1px solid var(--divider-color);background:none;color:var(--primary-text-color);padding:5px 12px;cursor:pointer}.chip.on{background:var(--primary-color);color:var(--text-primary-color,#fff);border-color:var(--primary-color)}
.week{display:grid;grid-template-columns:46px 1fr;gap:6px 8px;align-items:center}
.bar{position:relative;height:34px;border-radius:6px;background:var(--secondary-background-color);overflow:hidden;cursor:pointer;outline:2px solid transparent}.bar.sel{outline-color:var(--primary-color)}
.seg{position:absolute;top:0;bottom:0;display:flex;align-items:center;justify-content:center;font-size:12px;color:#fff;text-shadow:0 0 3px #000;border-right:1px solid rgba(0,0,0,.35);overflow:hidden}
.axis{display:flex;justify-content:space-between;font-size:11px;color:var(--secondary-text-color);grid-column:2}
input,select{font:inherit;padding:6px;border-radius:6px;border:1px solid var(--divider-color);background:var(--secondary-background-color);color:var(--primary-text-color)}
input[type=number]{width:80px}
.ov{position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:50;display:flex;align-items:center;justify-content:center}
.pn{background:var(--card-background-color);border-radius:14px;padding:16px 20px;min-width:300px;max-width:92vw;max-height:88vh;overflow:auto;box-shadow:0 8px 30px rgba(0,0,0,.6)}
.pn h3{margin:14px 0 4px;font-size:12px;text-transform:uppercase;color:var(--secondary-text-color)}
.hdr{display:flex;justify-content:space-between;align-items:center;gap:10px}.hdr h2{margin:0}
.scroll{overflow:auto}
.fl{margin:18px 4px 8px;font-size:18px;font-weight:500}
@media(max-width:600px){
.top{flex-wrap:nowrap;gap:4px;padding:6px 8px;padding-top:max(6px,env(safe-area-inset-top));padding-left:max(8px,env(safe-area-inset-left));padding-right:max(8px,env(safe-area-inset-right))}
.top h1{font-size:17px;margin:0;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.top .tab{display:none}.tabsel{display:block;min-height:44px;max-width:44vw;font-size:16px}
.wrap{padding:8px;padding-left:max(8px,env(safe-area-inset-left));padding-right:max(8px,env(safe-area-inset-right));padding-bottom:max(24px,env(safe-area-inset-bottom))}
.rooms{padding:8px;gap:8px;justify-content:flex-start}.rooms>*{flex:1 1 calc(50% - 4px);max-width:calc(50% - 4px)}
.mini{display:block;cursor:pointer;text-align:center;padding:6px 2px;-webkit-tap-highlight-color:transparent}.room .ctl{display:none}.mn{font-size:14px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.mt{font-size:34px;font-weight:300;line-height:1.15}.mt span{font-size:14px;margin-left:2px}.ms{font-size:13px;font-weight:500;margin-top:2px}
.modal{align-items:flex-end}.mbox{width:100vw;max-width:100vw;height:96vh;height:96dvh;max-height:96dvh;border-radius:16px 16px 0 0;box-sizing:border-box}
.bt{min-height:44px;padding:8px 16px}.sw{width:56px;height:32px;border-radius:16px}.sw:after{top:4px;left:4px;width:24px;height:24px}.sw.on:after{left:28px}
.chip{min-height:40px}input,select{font-size:16px;min-height:40px}
.mbox{padding:12px;padding-bottom:max(12px,env(safe-area-inset-bottom))}
.row{flex-wrap:wrap}
}
`;

class ClimateControlPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "control"; this._data = null; this._last = 0; this._cards = {};
    this._edit = { room: null, kind: "heat", day: "mon", steps: null, dirty: false }; this._pop = null; this._err = null;
    this.shadowRoot.addEventListener("click", (e) => this._click(e));
    this.shadowRoot.addEventListener("change", (e) => this._change(e));
  }
  set hass(h) {
    this._hass = h;
    if (!this._started) { this._started = true; this._load(); setInterval(() => { if (!this._edit.dirty && !this._sdirty) this._load(); }, 60000); }
    if (this._data && this._started) {  // reload the room data as soon as a hold starts or ends, instead of waiting for the minute timer
      const sig = this._data.rooms.map((r) => (h.states[r.hold_entity] || {}).state).join("|");
      if (this._hsig !== undefined && sig !== this._hsig) this._load();
      this._hsig = sig;
    }
    const n = Date.now();
    if (this._ctl) this._ctl.hass(h);
    if (n - this._last < 1500) return;
    this._last = n;
    const a = this.shadowRoot.activeElement;
    if (a && (a.tagName === "INPUT" || a.tagName === "SELECT")) return;
    if (this.tab === "settings" && this._sdirty) return;
    if (this.tab !== "control") this._view();
    else this._ctl && this._ctl.update();
  }
  set narrow(v) { v = !!v; if (v !== this._narrow) { this._narrow = v; if (this._data || this._err) this._shell(); } } set panel(v) {} set route(v) {}

  async _load() {
    try {
      this._data = await this._hass.callWS({ type: "climate_control/get" });
      this._err = null;
      try { this._pending = await this._hass.callWS({ type: "climate_control/pending" }); } catch (e) { this._pending = []; }
      const ids = this._data.rooms.map((r) => r.key).join();
      if (ids !== this._ids) { this._ids = ids; this._ctl = null; }
      if (!this._edit.room || !this._data.rooms.find((r) => r.key === this._edit.room)) this._pick(this._data.rooms[0] && this._data.rooms[0].key);
    } catch (e) { this._err = e.message || "Climate Control is not set up yet."; }
    this._shell();
  }
  _pick(key) {
    const r = this._data.rooms.find((x) => x.key === key);
    const kind = r && r.ac && this._edit.kind === "cool" ? "cool" : "heat";
    this._edit = { room: key, kind, day: this._edit.day || "mon", steps: r ? JSON.parse(JSON.stringify(kind === "cool" ? r.cool_steps : r.steps)) : null, dirty: false };
  }
  _st(id) { return id ? this._hass.states[id] : undefined; }
  _ok(id) { const s = this._st(id); return s && s.state !== "unavailable" && s.state !== "unknown" ? s : null; }

  _shell() {
    const tabs = [["control", "Control"], ["schedules", "Schedules"], ["status", "Status"], ["usage", "Usage"], ["graphs", "Graphs"], ["settings", "Settings"]];
    this.shadowRoot.innerHTML = `<style>${CSS}</style><div class="top">${this._narrow ? `<button class="mb" data-act="menu" title="Open the Home Assistant menu" aria-label="Menu">&#9776;</button>` : ""}<h1>Climate Control</h1><select class="tabsel" data-act="tabsel" aria-label="Page">${tabs.map((t) => `<option value="${t[0]}"${this.tab === t[0] ? " selected" : ""}>${t[1]}</option>`).join("")}</select>${tabs.map((t) => `<button class="tab ${this.tab === t[0] ? "on" : ""}" data-act="tab" data-t="${t[0]}">${t[1]}</button>`).join("")}</div><div class="wrap" id="view"></div>`;
    this._view(true);
  }

  _view(force) {
    const v = this.shadowRoot.getElementById("view");
    if (!v) return;
    if (this._err) { v.innerHTML = `<div class="card"><h2>Not available</h2>${esc(this._err)}<br>Add the Climate Control integration under Settings → Devices &amp; services.</div>`; return; }
    if (!this._data) { v.innerHTML = `<div class="card">Loading…</div>`; return; }
    if (!this._data.rooms.length && this.tab !== "settings") { v.innerHTML = `<div class="card"><h2>No rooms yet</h2>Rooms are Home Assistant areas. Put your radiator thermostats in areas (Settings → Areas, labels &amp; zones), and they appear here.</div>`; return; }
    if (this.tab === "control") { if (force || !v.firstChild || !v.querySelector(".rooms")) this._control(v); else this._ctl.update(); }
    else if (this.tab === "schedules") this._schedules(v);
    else if (this.tab === "status") this._status(v);
    else if (this.tab === "usage") this._usage(v);
    else if (this.tab === "graphs") this._graphs(v);
    else { this._settings(v); this._bindFix(v); }
  }

  _roomArea(room) {
    if (room.area_id) return room.area_id;
    const ents = this._hass.entities || {}, devs = this._hass.devices || {};
    const first = ents[room.climates[0]];
    let area = first && first.area_id;
    if (!area && first && first.device_id) area = (devs[first.device_id] || {}).area_id;
    return area;
  }
  _floorOf(room) {
    const a = (this._hass.areas || {})[this._roomArea(room)];
    const f = a && a.floor_id && (this._hass.floors || {})[a.floor_id];
    return f ? { id: f.floor_id, name: f.name, level: f.level ?? 0 } : null;
  }
  _floorGroups(rooms) {
    const g = {};
    rooms.forEach((r) => {
      const f = this._floorOf(r) || { id: "_", name: "Other rooms", level: -999 };
      (g[f.id] = g[f.id] || { title: f.name, level: f.level, rooms: [] }).rooms.push(r);
    });
    const list = Object.values(g).sort((a, b) => b.level - a.level);
    if (list.length === 1 && list[0].level === -999) list[0].title = "";
    return list;
  }

  /* ---------- Control ---------- */
  _control(v) {
    v.innerHTML = "";
    const d = this._data;
    const wrap = document.createElement("div"); wrap.className = "ctlwrap"; v.appendChild(wrap);
    const top = document.createElement("div");
    wrap.appendChild(top);
    const grids = {};
    const groups = this._floorGroups(d.rooms), widest = Math.max(1, ...groups.map((g) => g.rooms.length));
    const fit = () => {  // the whole block is as wide as the most rooms that fit across, so the top cards and level headings line up with the room cards
      const W = v.clientWidth || 777, cols = Math.max(1, Math.min(widest, Math.floor((W - 26 + 12) / 242)));
      if (W <= 600) { wrap.style.width = "100%"; return; }  // phone: one full-width column
      wrap.style.width =(cols * 230 + (cols - 1) * 12 + 26) + "px";
    };
    if (this._ctlRO) this._ctlRO.disconnect();
    this._ctlRO = new ResizeObserver(fit); this._ctlRO.observe(v); fit();
    groups.forEach((g) => {
      if (g.title) { const hd = document.createElement("h2"); hd.className = "fl"; hd.textContent = g.title; wrap.appendChild(hd); }
      const gr = document.createElement("div"); gr.className = "rooms"; wrap.appendChild(gr);
      g.rooms.forEach((r) => { grids[r.key] = gr; });
    });
    const rooms = d.rooms.map((r) => {
      const el = document.createElement("div"); el.className = "card room"; el.style.padding = "8px";
      el.innerHTML = `<ha-icon class="lk" icon="mdi:lock"></ha-icon><div class="lockov"></div><div class="mini"></div><div class="ctl">${r.climates.length > 1 ? `<div class="mn" style="text-align:center;font-size:16px;padding:4px 0 0">${esc(r.name)}</div>` : ""}<div class="dialwrap"><div class="dial"></div><div class="dialov" title="Click to change this room"></div></div><div class="extras"></div><div class="rdial"></div><div class="others sub" style="padding:4px 8px"></div></div>`;
      grids[r.key].appendChild(el);
      const dial = el.querySelector(".dial");
      // the dial is display only: a click opens the thermostat pop-out, where the change is made
      el.querySelector(".dialov").onclick = () => this._ctl.open(r.key);
      el.querySelector(".mini").onclick = () => this._ctl.open(r.key);  // phone: the compact tile opens the full-screen room sheet
      const nm = (e) => (r.climates.length > 1 ? ((this._st(e) || {}).attributes || {}).friendly_name || e : r.name);  // with several thermostats in a room each dial carries its own name
      const mk = () => { const c = document.createElement("hui-thermostat-card"); c.setConfig({ type: "thermostat", entity: r.climate, name: nm(r.climate) });
        const ex = el.querySelector(".extras"); el._extra = [];
        const zm = r.climates.length > 1 ? Math.max(0.28, 1 / r.climates.length - 0.03) : 1; el._zm = zm;
        el._fixz = () => { if (el._zm < 1) el.querySelectorAll(".dialwrap").forEach((w) => { const dd = w.querySelector(".dial"); if (dd && dd.offsetHeight) w.style.height = Math.ceil(dd.offsetHeight * el._zm) + "px"; }); };  // scaling does not shrink the layout box, so size each wrapper to its scaled dial
        if (zm < 1 && window.ResizeObserver) { const ro = new ResizeObserver(el._fixz); el.querySelectorAll(".dial").forEach((d) => ro.observe(d)); setTimeout(el._fixz, 400); setTimeout(el._fixz, 1500); }
        if (zm < 1) { dial.style.transform = `scale(${zm})`; dial.style.transformOrigin = "top center"; }  // several thermostats: the card stays the same size, so each dial is smaller
        r.climates.filter((e) => e !== r.climate).forEach((e) => { const w = document.createElement("div"); w.className = "dialwrap xdial"; const dd = document.createElement("div"); dd.className = "dial"; if (zm < 1) { dd.style.transform = `scale(${zm})`; dd.style.transformOrigin = "top center"; } w.appendChild(dd); const ov = document.createElement("div"); ov.className = "dialov"; ov.title = "Click to change this room"; ov.onclick = () => this._ctl.open(r.key); w.appendChild(ov); const k = document.createElement("hui-thermostat-card"); k.setConfig({ type: "thermostat", entity: e, name: nm(e) }); k.hass = this._hass; dd.appendChild(k); ex.appendChild(w); el._extra.push(k); }); c.hass = this._hass; dial.appendChild(c); el._dial = c; el._dialEnt = r.climate; };
      if (customElements.get("hui-thermostat-card")) mk();
      else Promise.race([customElements.whenDefined("hui-thermostat-card"), new Promise((res) => setTimeout(res, 8000))]).then(() => { if (customElements.get("hui-thermostat-card")) mk(); else dial.innerHTML = `<div class="sub" style="padding:16px">${esc(r.name)}: dial unavailable. Open the thermostat from the Status tab.</div>`; });
      return { r, el };
    });
    this._ctl = {
      hass: (h) => { rooms.forEach((x) => { if (x._rdCard) x._rdCard.hass = this._roomHass(x); if (x._dlgCard && this._dlgKey === x.r.key) x._dlgCard.hass = this._roomHass(x); if (x.el._dial) x.el._dial.hass = h; (x.el._extra || []).forEach((k) => { k.hass = h; }); }); if (this._dlgDial) this._dlgDial.hass = h; (this._dlgX || []).forEach((k) => { k.hass = h; }); },
      close: () => { const m = this.shadowRoot.getElementById("rmodal"); if (m) m.remove(); this._dlgKey = null; this._dlgDial = null; this._dlgX = []; },
      open: (key) => {
        this._ctl.close();
        const x = rooms.find((q) => q.r.key === key); if (!x) return;
        const m = document.createElement("div"); m.id = "rmodal"; m.className = "modal";
        m.innerHTML = `<div class="mbox"><div class="row"><b>${esc(x.r.name)}</b><button class="bt" data-close="1">Close</button></div><div class="mdial"></div><div class="mbody sub"></div></div>`;
        m.onclick = (e) => { if (e.target === m || e.target.dataset.close) this._ctl.close(); };
        this.shadowRoot.appendChild(m);
        this._dlgKey = key; this._dlgDial = null; x._dlgEnt = null;
        this._ctl.fill(x);
      },
      fill: (x) => {
        const m = this.shadowRoot.getElementById("rmodal"); if (!m || !x.ctl) return;
        const c = x.ctl, dialBox = m.querySelector(".mdial");
        if (x.r.led) {
          if (x._dlgEnt !== "room" && customElements.get("hui-thermostat-card")) {
            dialBox.innerHTML = ""; const card = document.createElement("hui-thermostat-card");
            card.setConfig({ type: "thermostat", entity: "climate.cc_room_" + x.r.key, name: x.r.name }); dialBox.appendChild(card);
            x._dlgCard = card; x._dlgEnt = "room"; this._dlgDial = null; this._dlgX = [];
          }
          if (x._dlgCard) x._dlgCard.hass = this._roomHass(x);
        } else if (customElements.get("hui-thermostat-card") && x._dlgEnt !== c.want) {
          dialBox.innerHTML = ""; const card = document.createElement("hui-thermostat-card");
          card.setConfig({ type: "thermostat", entity: c.want, name: x.r.climates.length > 1 ? ((this._st(c.want) || {}).attributes || {}).friendly_name || c.want : x.r.name }); card.hass = this._hass; dialBox.appendChild(card);
          this._dlgDial = card; x._dlgEnt = c.want; this._dlgX = [];
          if (x.r.climates.length > 1) x.r.climates.filter((e) => e !== c.want).forEach((e) => { const k = document.createElement("hui-thermostat-card"); k.setConfig({ type: "thermostat", entity: e, name: ((this._st(e) || {}).attributes || {}).friendly_name || e }); k.hass = this._hass; dialBox.appendChild(k); this._dlgX.push(k); });
        }
        if (this.shadowRoot.activeElement && this.shadowRoot.activeElement.tagName === "SELECT") return;  // do not redraw under an open dropdown
        const body = m.querySelector(".mbody");
        body.innerHTML = (c.away ? `<div class="banner">✈ Away mode is on. Changes are locked until Away mode is switched off.</div>` : "") +
          (x.r.led ? `<div style="font-weight:600;margin:8px 0 4px">Radiator valves</div><div class="sub">Driven by the room sensor (${esc((this._st(x.r.sensor) || {}).state)} °C measured${x.r.sensor_offset ? `, ${x.r.sensor_offset > 0 ? "+" : "-"} ${Math.abs(x.r.sensor_offset)} correction` : ""}).</div>${this._valveDetailHtml(x.r)}` : "") +
          `<hr style="border:0;border-top:1px solid var(--divider-color,#444);margin:12px 0 8px"><div style="font-weight:600;margin-bottom:4px">Room settings</div>` +
          `<div class="row"><span>Room enabled</span><button class="bt ${c.en ? "on" : ""}" data-act="flag" data-e="${x.r.enabled_entity}">${c.en ? "Enabled" : "Switched off"}</button></div>` +
          (c.srcLine && !c.coolOn ? `<div style="margin:8px 0">${c.srcLine}</div>` : "") +
          `<div style="margin:8px 0">${c.presetLine}</div>` +
          `<div class="row"><span>Schedule<div class="sub">Open this room's ${c.coolOn ? "cooling" : "heating"} schedule</div></span><button class="bt" data-sched="1">Open schedule</button></div>` +
          (x.r.climates.length > 1 ? `<div class="sub" style="margin-top:6px">These room settings apply to all ${x.r.climates.length} thermostats in this room.</div>` : "") +
          (x.r.climates.length && !x.r.ac ? `<hr style="border:0;border-top:1px solid var(--divider-color,#444);margin:12px 0 8px"><div style="font-weight:600;margin-bottom:4px">Move a thermostat to another room</div>` + x.r.climates.map((e, n) => `<div class="row"><span>${esc(((this._st(e) || {}).attributes || {}).friendly_name || e)}</span><span><select data-mvsel="${n}">${Object.values(this._hass.areas || {}).sort((p, q) => p.name.localeCompare(q.name)).map((ar) => `<option value="${esc(ar.area_id)}" ${ar.area_id === x.r.area_id ? "selected" : ""}>${esc(ar.name)}</option>`).join("")}</select> <button class="bt" data-mv="${n}">Move</button></span></div>`).join("") : "") +
          (x.r.ac && d.cooling_entity ? `<hr style="border:0;border-top:1px solid var(--divider-color,#444);margin:12px 0 8px"><div style="font-weight:600;margin-bottom:4px">House</div><div class="row"><span>Mode<div class="sub">Applies to the whole house. Cooling stops all heating in every room.</div></span><span><button class="bt ${c.coolOn ? "" : "on"}" data-md="heat" title="Normal heating: the heating schedules run, gas or the air conditioner, and nothing cools.">Heating</button> <button class="bt ${c.coolOn ? "on" : ""}" data-md="cool" title="Cooling: no room is heated (radiator valves held at frost) and the air conditioners follow their cooling schedules.">Cooling</button></span></div>` : "");
        this._bindFix(body);
        body.querySelectorAll("button[data-sched]").forEach((btn) => btn.onclick = () => {
          this._edit.kind = c.coolOn && x.r.ac ? "cool" : "heat"; this._pick(x.r.key); this._ctl.close(); this.tab = "schedules"; this._pop = null; this._shell();
        });
        body.querySelectorAll("button[data-mv]").forEach((btn) => btn.onclick = async () => {
          const n = +btn.dataset.mv, ent = x.r.climates[n], area = (body.querySelector(`select[data-mvsel="${n}"]`) || {}).value;
          if (!ent || !area || area === x.r.area_id) { window.alert("Choose a different area first."); return; }
          try { await this._hass.callWS({ type: "climate_control/set_area", entity_id: ent, area_id: area }); this._ctl.close(); setTimeout(async () => { await this._load(); this._view(); }, 6000); }
          catch (e) { window.alert("Could not move it: " + (e.message || e)); }
        });
        body.querySelectorAll("button[data-md]").forEach((btn) => btn.onclick = async () => {
          const toCool = btn.dataset.md === "cool";
          if (toCool === !!c.coolOn) return;
          if (toCool && !window.confirm("Switch the whole house to COOLING?\n\nHeating stops in every room (radiator valves are held at frost) and the air conditioners follow their cooling schedules.")) return;
          await this._hass.callService("switch", toCool ? "turn_on" : "turn_off", {}, { entity_id: d.cooling_entity });
        });
        body.querySelectorAll("select.presel").forEach((sel) => sel.onchange = async () => {
          const v = sel.value; sel.value = "";
          if (!v) return;
          const msg = v === "cancel" ? { type: "climate_control/cancel_hold" } : v === "advance" ? { type: "climate_control/advance" } : { type: "climate_control/boost", minutes: Number(v) };
          try { await this._hass.callWS({ ...msg, room: x.r.key }); } catch (e) { window.alert("Could not do that: " + (e.message || "error")); }
        });
        body.querySelectorAll("select.srcsel").forEach((sel) => sel.onchange = () => this._hass.callService("select", "select_option", { option: sel.value }, { entity_id: x.r.source_entity }));
      },
      update: () => {
        const away = (this._st(d.away_entity) || {}).state === "on";
        const dem = (this._st(d.demand_entity) || {}).state === "on";
        const sw = (this._st(d.boiler) || {}).state, boilerBad = !sw || ["unavailable", "unknown"].includes(sw), boiler = d.call_on === undefined ? sw : d.call_on ? "on" : "off";
        const np = (this._pending || []).length;
        const calling = away ? [] : (d.calling || []);
        const cool = !!d.cooling_entity && (this._st(d.cooling_entity) || {}).state === "on";
        const acNames = (act) => away ? [] : d.rooms.filter((r) => r.ac && r.method === (act === "cooling" ? "cool" : "ac") && ((this._st(r.ac) || {}).attributes || {}).hvac_action === act).map((r) => r.name);
        const acRow = (act) => { const n = acNames(act), word = act === "cooling" ? "cooling" : "heating"; return `<div class="row"><span>Air conditioner ${word} call<div class="sub">${n.length ? `Air conditioner ${word}: ` + n.map(esc).join(", ") : `No air conditioner is ${word}.`}</div></span><span>${n.length ? DOT.g + " Running" : DOT.b + " Idle"}</span></div>`; };
        const modeBtns = d.cooling_entity ? `<div class="row"><span>Mode<div class="sub">Applies to the whole house. Cooling stops all heating in every room.</div></span><span style="display:flex;flex-direction:column;gap:6px;width:110px;flex:none"><button class="bt ${cool ? "" : "on"}" data-md="heat" title="Normal heating: the heating schedules run, gas or the air conditioner, and nothing cools.">Heating</button> <button class="bt ${cool ? "on" : ""}" data-md="cool" title="Cooling: no room is heated (radiator valves held at frost) and the air conditioners follow their cooling schedules.">Cooling</button></span></div>` : "";
        const awayRow = `<div class="row"><span title="Works in both heating and cooling mode: turns every air conditioner off and holds every radiator at the frost temperature, so the boiler only runs to stop the house freezing. Controls are locked until Away mode is switched off.">Away mode<div class="sub">Heating and cooling: air conditioners off, radiators held at frost protection</div></span><span style="display:flex;width:110px;flex:none"><button class="bt ${away ? "on" : ""}" style="width:100%" data-act="flag" data-e="${d.away_entity}">${away ? "On" : "Off"}</button></span></div>`;
        top.innerHTML = (np ? `<div class="card" style="border-color:var(--primary-color)"><div class="row"><span>${np} thermostat${np > 1 ? "s are" : " is"} in no area, so not controlled</span><button class="bt on" data-act="tab" data-t="settings">Choose areas</button></div></div>` : "") +
          (away ? `<div class="banner">✈ <b>Away mode is on.</b> ${cool ? "The air conditioners are off and the radiator valves are held at the frost temperature" : `Thermostats are held at the frost temperature (${d.frost} °C) and the boiler only runs for frost protection`}. Controls are locked until Away mode is switched off.</div>` : "") +
          (boilerBad && boiler === "on" && !cool ? `<div class="banner">${DOT.r} <b>The boiler is being called for heat but its switch is unavailable.</b> Home Assistant cannot reach it, so it cannot be switched on. The call is still recorded, and the switch will follow as soon as it is back.</div>` : "") +
          `<div class="topgrid"><div class="card"><h2>House</h2>${modeBtns}${awayRow}</div>` +
          (cool ? `<div class="card"><h2>Cooling</h2>${acRow("cooling")}<div class="sub" style="margin-top:6px">The air conditioners follow each room's cooling schedule. Rooms without an air conditioner are hidden while cooling.</div></div>`
            : `<div class="card"><h2>Heating</h2><div class="row"><span>Boiler heating call<div class="sub">${calling.length ? "Calling for heat: " + calling.map(esc).join(", ") : boiler === "on" ? "No room is calling now. The boiler is finishing its minimum on-time or off delay." : "No room is calling for heat."}</div></span><span>${boiler === "on" ? (calling.length ? DOT.g + " Running" : DOT.o + " Run-down") : DOT.b + " Idle"}${boilerBad ? "<br>" + DOT.r + " switch unavailable" : ""}</span></div>${d.ac_mode ? acRow("heating") : ""}</div>`) + `</div>`;
        top.querySelectorAll("button[data-md]").forEach((btn) => btn.onclick = async () => {
          const toCool = btn.dataset.md === "cool";
          if (toCool === cool) return;
          if (toCool && !window.confirm("Switch the whole house to COOLING?\n\nHeating stops in every room (radiator valves are held at frost) and the air conditioners follow their cooling schedules.")) return;
          await this._hass.callService("switch", toCool ? "turn_on" : "turn_off", {}, { entity_id: d.cooling_entity });
        });
        rooms.forEach((x) => {
          x.el.hidden = cool && !x.r.ac;
          if (x.el._fixz) x.el._fixz();
          const msx = x.r.method_entity ? this._st(x.r.method_entity) : null, want = x.r.ac && (cool || (msx && msx.state === "Air conditioner")) ? x.r.ac : x.r.climate;  // the dial shows whichever device is doing the work
          if (x.el._dial && x.el._dialEnt !== want) { x.el._dial.setConfig({ type: "thermostat", entity: want, name: x.r.climates.length > 1 ? ((this._st(want) || {}).attributes || {}).friendly_name || want : x.r.name }); x.el._dialEnt = want; x.el._dial.hass = this._hass; }
          x.el.classList.toggle("locked", away);
          const en = (this._st(x.r.enabled_entity) || {}).state === "on";
          const oth = x.el.querySelector(".others");
          const ms = x.r.method_entity ? this._st(x.r.method_entity) : null, ac = x.r.ac ? this._st(x.r.ac) : null;
          const eu = (d.energy_units || []).find((u) => u.entity === x.r.ac), modeTxt = away ? "Away (frost protection)" : !en ? "Off" : cool ? (x.r.ac ? (ms && ms.state === "Cooling" ? "Cooling" : "Cooling (air conditioner off)") : "Off while cooling") : (ms && ms.state === "Air conditioner" ? "Heating with air conditioner" : "Heating with boiler"),
            acLine = `Mode: <b>${modeTxt}</b>` + (x.r.boiler_call === false ? "<br>Not counted towards boiler calls" : "") + (eu && !cool ? `<br>Cheapest heat now: <b>${eu.cheapest === "ac" ? "Air conditioner" : "Gas"}</b>` : "") + (ac && want !== x.r.ac && x.r.ac && ac.state !== "off" ? `<br>Air conditioner: ${esc(ac.attributes.hvac_action || ac.state)}` : "") + (x.r.ac_power && this._ok(x.r.ac_power) ? `<br>Electricity use: ${this._st(x.r.ac_power).state} W` : "");
          const coolOn = d.cooling_entity && (this._st(d.cooling_entity) || {}).state === "on";
          const modeLine = x.r.ac && d.cooling_entity ? `<br><span class="sub">Mode (applies to the whole house):</span> <button class="bt ${coolOn ? "" : "on"}" data-m="heat" title="Normal heating: the heating schedule runs, gas or the air conditioner, and nothing cools.">Heat</button> <button class="bt ${coolOn ? "on" : ""}" data-m="cool" title="Cooling for the whole house: no room is heated, and the air conditioners follow their cooling schedules.">Cool</button>` : "";
          const coolLine = "";
          const haOn = (this._st(x.r.ha_entity) || {}).state === "on", hs = x.r.hold_entity ? this._st(x.r.hold_entity) : null;
          const held = !!(hs && hs.state && !["unknown", "unavailable"].includes(hs.state)), mins = held ? Math.max(0, Math.ceil((new Date(hs.state) - Date.now()) / 60000)) : 0;
          const sty = "background:var(--card-background-color,#1c1c1c);color:inherit;border:1px solid var(--divider-color,#444);border-radius:6px;padding:4px 6px";
          const presets = [["", "Choose…"], ...(haOn ? [["advance", "Advance schedule"]] : []), ["cancel", "Cancel overrides"], ...(coolOn ? [] : [["30", "Boost 30m"], ["60", "Boost 1h"], ["120", "Boost 2h"], ["180", "Boost 3h"]])];
          const tstat = x.r.climates.map((c) => this._st(c)).filter(Boolean).map((st) => st.attributes);
          const tb = tstat.find((a) => /^boost/i.test(a.preset_mode || "") || a.is_boosted), tov = tstat.find((a) => /^override/i.test(a.preset_mode || "") || a.is_override);
          const tbMin = tb ? (Number.isFinite(Number(tb.boost_time_remaining)) ? Number(tb.boost_time_remaining) : Number((/(\d+)\s*m/.exec(tb.preset_mode || "") || [])[1])) : NaN;
          const ths = (x.r.tholds || []).filter((t) => new Date(t.until) > Date.now()), thTxt = ths.map((t) => `${esc(((this._st(t.entity) || {}).attributes || {}).friendly_name || t.entity)}: <b>${Math.max(0, Math.ceil((new Date(t.until) - Date.now()) / 60000))} min left</b> (${t.boost ? "boost" : "held"} at ${t.temp} °C)`).join("<br>");
          const hold = ths.length ? thTxt : held ? `<b>${mins} min left</b> ${hs.attributes.temperature !== undefined ? `(held at ${hs.attributes.temperature} °C)` : ""}` : tb ? (Number.isFinite(tbMin) ? `<b>${tbMin} min left</b> (thermostat boost)` : "<b>thermostat boost</b>") : tov ? (x.r.own_until ? `<b>${Math.max(0, Math.ceil((new Date(x.r.own_until) - Date.now()) / 60000))} min left</b>, or until the next schedule change if that comes first (thermostat override)` : "<b>thermostat override</b> (timer starting…)") : "None";
          const heldLine = en && !away ? `<span class="sub" title="A manual hold, boost or advance set from here or on the thermostat. It lasts for the time shown, or until the next schedule step if that comes first, then the schedule takes over again. Use Preset, Cancel overrides to end it early.">Override:</span> ${hold}` : "";
          const presetLine = `<span class="sub" title="Same choices as the Wiser presets, for any make of thermostat. Boost adds ${d.boost_delta} °C (set under Configure, Manual changes and boost) for the time chosen, then goes back. Advance schedule jumps to the next step now. Cancel overrides returns to the schedule.">Preset:</span> <select class="presel" style="${sty}">${presets.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}</select>`;
          const ss = x.r.source_entity ? this._st(x.r.source_entity) : null;
          const srcLine = ss && !coolOn ? `<span class="sub" title="Automatic uses whichever of gas or the air conditioner is cheaper. Choose Air conditioner or Gas to force this room, even if it costs more.">Heating source:</span> <select class="srcsel" style="background:var(--card-background-color,#1c1c1c);color:inherit;border:1px solid var(--divider-color,#444);border-radius:6px;padding:4px 6px">${["Automatic", "Air conditioner", "Gas"].map((o) => `<option ${ss.state === o ? "selected" : ""}>${o}</option>`).join("")}</select>` : "";
          const extra = [heldLine, en ? "" : `${DOT.w} Switched off`].filter(Boolean).join("<br>");
          oth.innerHTML = (acLine ? acLine + coolLine + "<br>" : "") + (extra ? extra + "<br>" : "") + (x.r.sensor && this._ok(x.r.sensor) ? `<br><span title="The room sensor decides when this room needs heat and the boiler is called; the valves are told to open or close to match. Without a fresh sensor reading each valve decides for itself.">Room sensor${x.r.led ? " (in charge)" : ""}:</span> ${x.r.sensor_offset ? `${(parseFloat(this._st(x.r.sensor).state) + x.r.sensor_offset).toFixed(1)} °C (sensor ${this._st(x.r.sensor).state} ${x.r.sensor_offset > 0 ? "+" : "-"} ${Math.abs(x.r.sensor_offset)})` : `${this._st(x.r.sensor).state} °C`}${x.r.led ? ` - ${x.r.heat_call ? "<b>room wants heat</b>" : "room at target"}` : ""}` : "");
          x.ctl = { srcLine, presetLine, en, want, away, coolOn };
          const wa = (this._st(want) || {}).attributes || {}, act = wa.hvac_action, over = held || tb || tov || ths.length;
          const mstate = away ? "Away" : !en ? "Off" : over ? "Override" : x.r.led ? (x.r.heat_call ? "Heating" : "Idle") : act === "heating" ? "Heating" : act === "cooling" ? "Cooling" : "Idle";
          const mcol = away || !en ? "var(--disabled-text-color,#888)" : (x.r.led ? x.r.heat_call : act === "heating") ? "#f2a33a" : act === "cooling" ? "#4e9fe5" : "var(--primary-text-color)";
          const mini = x.el.querySelector(".mini");
          x.el.classList.toggle("led", !!x.r.led);
          const rdEl = x.el.querySelector(".rdial");
          if (rdEl) {
            if (x.r.led) {
              if (!x._rdInit) {
                x._rdInit = true;
                rdEl.innerHTML = `<div class="rdwrap" style="position:relative"><div class="rdcard"></div><div class="dialov" title="Click to change this room"></div></div><div class="rvalves sub" style="padding:2px 8px"></div>`;
                rdEl.querySelector(".dialov").onclick = () => this._ctl.open(x.r.key);
                if (customElements.get("hui-thermostat-card")) { const k = document.createElement("hui-thermostat-card"); k.setConfig({ type: "thermostat", entity: "climate.cc_room_" + x.r.key, name: x.r.climates.length > 1 ? "" : x.r.name }); rdEl.querySelector(".rdcard").appendChild(k); x._rdCard = k; }
              }
              if (x._rdCard) x._rdCard.hass = this._roomHass(x);
              const vn = this._valveNames(x.r); if (x._rvHtml !== vn) { rdEl.querySelector(".rvalves").innerHTML = vn; x._rvHtml = vn; }
            } else if (x._rdInit) { rdEl.innerHTML = ""; x._rdInit = false; x._rdCard = null; x._rvHtml = null; }
          }
          const rn = x.r.led ? this._roomNums(x.r) : null;
          const multi = x.r.climates.length > 1, fn = (e) => ((this._st(e) || {}).attributes || {}).friendly_name || e;
          const xs = multi ? x.r.climates.filter((e) => e !== want).map((e) => { const a = (this._st(e) || {}).attributes || {}, hc = a.hvac_action === "heating" ? "#f2a33a" : "var(--primary-text-color)"; return `<div style="margin-top:6px;border-top:1px solid var(--divider-color,#444);padding-top:4px"><div class="mn">${esc(fn(e))}</div><div class="mt" style="color:${hc};font-size:26px">${a.current_temperature ?? "–"}<span>°C</span></div><div class="sub">Target ${a.temperature ?? "–"} °C</div></div>`; }).join("") : "";
          if (mini) mini.innerHTML = x.r.led ? `<div class="mn">${esc(x.r.name)}</div><div class="mt" style="color:${mcol}">${rn.reading ?? "–"}<span>°C</span></div><div class="sub">Target ${rn.target ?? "–"} °C</div><div class="ms" style="color:${mcol}">${mstate}</div>` : `<div class="mn">${esc(multi ? fn(want) : x.r.name)}</div><div class="mt" style="color:${mcol}">${wa.current_temperature ?? "–"}<span>°C</span></div><div class="sub">Target ${wa.temperature ?? "–"} °C</div><div class="ms" style="color:${mcol}">${mstate}</div>${xs}`;
          if (this._dlgKey === x.r.key) this._ctl.fill(x);
          oth.querySelectorAll("button[data-m]").forEach((btn) => btn.onclick = async () => {
            const toCool = btn.dataset.m === "cool";
            if (toCool === coolOn) return;
            if (toCool && !window.confirm("Switch the whole house to COOLING?\n\nHeating stops in every room (radiator valves are held at frost) and the air conditioners follow their cooling schedules.")) return;
            await this._hass.callService("switch", toCool ? "turn_on" : "turn_off", {}, { entity_id: d.cooling_entity });
          });
        });
        v.querySelectorAll(".rooms").forEach((g) => { const none = ![...g.children].some((c) => !c.hidden); g.hidden = none; const hd = g.previousElementSibling; if (hd && hd.classList.contains("fl")) hd.hidden = none; });
      },
    };
    this._ctl.hass(this._hass); this._ctl.update();
  }

  /* ---------- Usage ---------- */
  _graphs(v) {
    let u = this._usageData;
    if (!u || Date.now() - (this._usageAt || 0) > 30000) {
      if (!this._usageBusy) {
        this._usageBusy = true;
        this._hass.callWS({ type: "climate_control/usage" }).then((r) => { this._usageData = r; this._usageAt = Date.now(); this._usageBusy = false; this._usageErr = null; if (this.tab === "graphs") this._view(); })
          .catch((e) => { this._usageBusy = false; this._usageAt = Date.now(); this._usageErr = (e && e.message) || "error"; if (this.tab === "graphs") this._view(); });
      }
    }
    if (!u) { v.innerHTML = `<div class="card">${this._usageErr ? "Graphs are not available: " + esc(this._usageErr) : "Loading…"}</div>`; return; }
    const iso = (t) => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`, now = Date.now();
    if (this._gdemo) {
      const real = Object.keys(u.rooms).filter((k) => !/sim/i.test(u.rooms[k]) && !/sim/i.test(k)), eff0 = u.boiler_eff / 100, gp0 = u.gas_price;
      const W = [1, 1.5, 1.2, 1.1, 1.0, 0.9, 0.5, 0.45, 0.8];  // relative size of each room's heating
      const rr = {}; real.forEach((k) => { rr[k] = u.rooms[k]; });
      const fake = [];
      for (let i = 0; i < 30; i++) {
        const cold = 0.6 + 0.4 * Math.sin(i / 3.1) + (i % 7 === 0 ? 0.3 : 0), rh = {}, eqv = {}, mins = {};
        real.forEach((k, j) => { const heat = Math.max(0, 6 * (W[j % W.length]) * cold * (0.8 + 0.4 * (((i * 7 + j * 13) % 10) / 10))); rh[k] = heat; eqv[k] = { kwh: heat / 4, cost: heat / eff0 * gp0 / 100 * 0.55 }; mins[k] = Math.round(heat / 1.0 * 60 / 2); });
        fake.push({ date: iso(new Date(now - i * 864e5)), room_heat: rh, room_ac_eq: eqv, rooms: mins });
      }
      u = { ...u, rooms: rr, days: fake };
    }
    const R = this._grange || "7", M = this._gmeasure || "gas";
    const from = { today: iso(new Date(now)), "7": iso(new Date(now - 6 * 864e5)), "30": iso(new Date(now - 29 * 864e5)) }[R];
    const days = u.days.filter((d) => d.date >= from), eff = u.boiler_eff / 100, gp = u.gas_price;
    const PAL = ["#4e9fe5", "#f2a33a", "#6cc070", "#d95d7c", "#9a7fd1", "#3cc4b8", "#e0d04a", "#a5826a", "#7aa2f7", "#e07a5f"], allKeys = Object.keys(u.rooms), colorOf = {};
    const acKeys = this._gdemo ? allKeys.filter((k) => /living|lounge|main bed/i.test(u.rooms[k])) : allKeys.filter((k) => ((this._data.rooms.find((r) => r.key === k) || {}).ac));
    const keys = M === "vs" ? acKeys : allKeys;
    allKeys.forEach((k, i) => { colorOf[k] = PAL[i % PAL.length]; });
    const heat = (d, k) => (d.room_heat || {})[k] || 0, eq = (d, k) => ((d.room_ac_eq || {})[k] || { cost: 0 }).cost;
    const fmt = { gas: (x) => x.toFixed(1) + " kWh", cost: (x) => "£" + x.toFixed(2), hours: (x) => x.toFixed(1) + " h" }[M === "vs" ? "cost" : M];
    const tot = (k, f) => days.reduce((a, d) => a + f(d, k), 0);
    const val = { gas: (d, k) => heat(d, k) / eff, cost: (d, k) => heat(d, k) / eff * gp / 100, hours: (d, k) => ((d.rooms || {})[k] || 0) / 60, vs: (d, k) => heat(d, k) / eff * gp / 100 }[M];
    const label = { gas: "Estimated gas used (kWh)", cost: "Estimated gas cost (£)", hours: "Hours called for heat", vs: "Gas cost against air conditioner cost (£)" }[M];
    const chip = (act, attr, k, cur, t) => `<button class="chip ${cur === k ? "on" : ""}" data-act="${act}" data-${attr}="${k}">${t}</button>`;
    let h = (this._gdemo ? `<div class="banner"><b>Example data.</b> These figures are made up to show what the charts will look like. Your real records are not changed.</div>` : "") +
      `<div class="chips">${[["today", "Today"], ["7", "7 days"], ["30", "Month"]].map(([k, t]) => chip("grange", "r", k, R, t)).join("")}<button class="chip ${this._gdemo ? "on" : ""}" data-act="gdemo" style="margin-left:auto">Example data</button></div>` +
      `<div class="chips">${[["gas", "Gas kWh"], ["cost", "Gas cost"], ["hours", "Hours called"], ["vs", "Gas v air conditioner"]].map(([k, t]) => chip("gmeasure", "m", k, M, t)).join("")}</div>`;
    const bars = keys.map((k) => ({ k, v: tot(k, val), a: M === "vs" ? tot(k, eq) : 0 }));
    const mx = Math.max(0.0001, ...bars.map((b) => Math.max(b.v, b.a)));
    const nice = (x) => { const e = Math.pow(10, Math.floor(Math.log10(x))), f = x / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * e; };
    const top = nice(mx), H = 200, fv = (x) => M === "hours" ? x.toFixed(1) : M === "gas" ? x.toFixed(1) : x.toFixed(2);
    h += `<div class="card"><h2>${label}</h2><div class="sub" style="margin-bottom:8px">${R === "today" ? "Today" : R === "7" ? "Last 7 days" : "Last 30 days"}, every room. Gas and cost are estimated from each room's radiator output and the time it called for heat.</div>` +
      `<div style="display:flex;gap:6px"><div style="display:flex;flex-direction:column;justify-content:space-between;height:${H}px;text-align:right" class="sub"><span>${fv(top)}</span><span>${fv(top / 2)}</span><span>0</span></div>` +
      `<div style="flex:1;display:flex;align-items:flex-end;gap:8px;height:${H}px;border-left:1px solid var(--divider-color,#444);border-bottom:1px solid var(--divider-color,#444);padding:0 6px">` +
      bars.map((b) => `<div style="flex:1;display:flex;align-items:flex-end;justify-content:center;gap:3px;height:100%" title="${esc(u.rooms[b.k])}: ${M === "vs" ? "gas " + fmt(b.v) + ", air conditioner " + fmt(b.a) : fmt(b.v)}"><div style="width:${M === "vs" ? "45%" : "70%"};height:${(b.v / top * 100).toFixed(1)}%;min-height:${b.v > 0 ? 2 : 0}px;background:${colorOf[b.k]};border-radius:3px 3px 0 0"></div>${M === "vs" ? `<div style="width:45%;height:${(b.a / top * 100).toFixed(1)}%;min-height:${b.a > 0 ? 2 : 0}px;background:${colorOf[b.k]};opacity:.45;border-radius:3px 3px 0 0"></div>` : ""}</div>`).join("") + `</div></div>` +
      `<div style="display:flex;gap:6px"><div style="width:${String(fv(top)).length * 7 + 6}px"></div><div style="flex:1;display:flex;gap:8px;padding:0 6px">${bars.map((b) => `<div style="flex:1;text-align:center;font-size:11px;line-height:1.2;overflow-wrap:anywhere" class="sub">${esc(u.rooms[b.k])}<br><b>${fmt(b.v)}</b></div>`).join("")}</div></div>` +
      (M === "vs" ? `<div class="sub" style="margin-top:8px">Only rooms with an air conditioner are shown. Solid bar: gas cost. Pale bar: what the same heat would cost with an air conditioner in that room.</div>` : "") + `</div>`;
    if (R !== "today") {
      const dd = days.slice().reverse(), dt = (d) => keys.reduce((a, k) => a + val(d, k), 0), dmx = Math.max(0.0001, ...dd.map(dt));
      h += `<div class="card"><h2>Per day</h2><div class="sub" style="margin-bottom:6px">${M === "vs" ? "Gas cost" : label}, one column per day, stacked by room.</div><div style="display:flex;align-items:flex-end;gap:3px;height:140px;border-bottom:1px solid var(--divider-color,#444)">` +
        dd.map((d) => `<div title="${esc(d.date)}: ${fmt(dt(d))}" style="flex:1;height:${(dt(d) / dmx * 100).toFixed(1)}%;min-height:${dt(d) > 0 ? 2 : 0}px;display:flex;flex-direction:column-reverse;border-radius:2px 2px 0 0;overflow:hidden">${keys.filter((k) => val(d, k) > 0).map((k) => `<div title="${esc(u.rooms[k])}: ${fmt(val(d, k))}" style="height:${(val(d, k) / dt(d) * 100).toFixed(1)}%;background:${colorOf[k]}"></div>`).join("")}</div>`).join("") +
        `</div><div class="row" style="border:0;padding:2px 0"><span class="sub">${esc(dd[0] ? dd[0].date : "")}</span><span class="sub">${esc(dd.length ? dd[dd.length - 1].date : "")}</span></div><div style="display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:6px">${keys.map((k) => `<span class="sub"><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${colorOf[k]};margin-right:4px"></span>${esc(u.rooms[k])}</span>`).join("")}</div></div>`;
    }
    v.innerHTML = h;
  }

  _usage(v) {
    const u = this._usageData;
    if (!u || Date.now() - (this._usageAt || 0) > 30000) {
      if (!this._usageBusy) {
        this._usageBusy = true;
        this._hass.callWS({ type: "climate_control/usage" }).then((r) => { this._usageData = r; this._usageAt = Date.now(); this._usageBusy = false; this._usageErr = null; if (this.tab === "usage" || this.tab === "graphs") this._view(); })
          .catch((e) => { this._usageBusy = false; this._usageAt = Date.now(); this._usageErr = (e && e.message) || "error"; if (this.tab === "usage" || this.tab === "graphs") this._view(); });
      }
    }
    if (!u) { v.innerHTML = `<div class="card">${this._usageErr ? "Usage is not available: " + esc(this._usageErr) : "Loading…"}</div>`; return; }
    const iso = (t) => `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
    const P = this._period || "today", now = Date.now();
    const from = { today: iso(new Date(now)), yesterday: iso(new Date(now - 864e5)), "7": iso(new Date(now - 6 * 864e5)), "30": iso(new Date(now - 29 * 864e5)) }[P];
    const to = P === "yesterday" ? from : "9999";
    const days = u.days.filter((d) => d.date >= from && d.date <= to);
    const sum = (f) => days.reduce((a, d) => a + (f(d) || 0), 0), gbp = (x) => "£" + x.toFixed(2), num = (x, n = 1) => x.toFixed(n);
    const gasDays = days.filter((d) => d.gas_kwh != null), estDays = days.filter((d) => d.gas_heat_kwh_est != null);
    const rooms = {}; days.forEach((d) => Object.entries(d.rooms || {}).forEach(([k, m]) => { rooms[k] = (rooms[k] || 0) + m; }));
    const acs = {}; days.forEach((d) => Object.entries(d.ac || {}).forEach(([k, a]) => { const t = acs[k] || (acs[k] = { kwh: 0, cost: 0, heat: 0, hours: 0 }); t.kwh += a.kwh; t.cost += a.cost; t.heat += a.heat_kwh; t.hours += a.hours; }));
    const acCost = sum((d) => d.ac_cost), acEq = sum((d) => d.ac_gas_equiv_cost), acHeat = sum((d) => d.ac_heat_kwh), acKwh = sum((d) => d.ac_kwh);
    const row = (a, b, tip) => `<div class="row"><span${tip ? ` title="${esc(tip)}"` : ""}>${a}</span><span>${b}</span></div>`;
    let h = `<div class="chips">${[["today", "Today"], ["yesterday", "Yesterday"], ["7", "7 days"], ["30", "30 days"]].map(([k, t]) => `<button class="chip ${P === k ? "on" : ""}" data-act="period" data-p="${k}">${t}</button>`).join("")}</div>`;
    const starts = sum((d) => d.boiler_starts), hrs = sum((d) => d.boiler_hours);
    h += `<div class="card"><h2>Gas heating</h2>` + row("Boiler on for", `${num(hrs)} h`, "How long the boiler was called for heat, measured by Climate Control (radiator heating only, not hot water).") +
      row("Boiler starts", `${starts}`, "How many times the boiler was switched on. Many short starts suggest widening the start and stop gap in Configure → Settings.") +
      row("Average run", starts ? `${Math.round(hrs * 60 / starts)} min` : "–", "Average time the boiler stays on each start. Longer, less frequent runs are gentler on the boiler.");
    if (u.gas_meter) {
      h += row("Gas used by the whole house", gasDays.length ? `${num(sum((d) => d.gas_kwh))} kWh · ${gbp(sum((d) => d.gas_kwh) * u.gas_price / 100)}` : "not reported yet", "From your gas meter sensor. It arrives a day late and includes hot water and cooking. Cost is the unit rate only, with no standing charge.") +
        (gasDays.length && gasDays.length < days.length ? `<div class="sub">Your supplier data covers ${gasDays.length} of these ${days.length} days so far.</div>` : "");
    } else h += `<div class="sub">Add your gas sensor under Configure → Energy usage sensors to see gas use here.</div>`;
    h += row("Estimated gas for heating", estDays.length ? `${num(sum((d) => d.gas_heat_kwh_est))} kWh · ${gbp(sum((d) => d.gas_heat_cost_est))}` : "learning…", "Worked out from the boiler's run time. Needs about a week of days that have both boiler hours and a gas figure, with different amounts of heating, before it can be learned.");
    const both = days.filter((d) => d.gas_heat_kwh_est > 0 && Object.values(d.room_heat || {}).some((v) => v > 0));
    const hSum = both.reduce((t, d) => t + Object.values(d.room_heat).reduce((x, y) => x + y, 0), 0), gSum = both.reduce((t, d) => t + d.gas_heat_kwh_est, 0);
    h += row("Implied boiler efficiency", both.length && gSum > 0 ? `${Math.round(hSum / gSum * 100)}% <span class="sub">(set to ${Math.round(u.boiler_eff)}%)</span>` : "needs more data", "Heat the radiators received (from the room ratings) divided by the gas used for heating (learned from your gas totals). If it is far below the setting, check that every heated room has its radiator output entered. If it is far above, the radiator figures or flow temperature may be too high. A rough guide, not a measurement.") +
      (both.length ? `<div class="sub">Based on ${both.length} day${both.length > 1 ? "s" : ""} with radiator output, boiler hours and a gas figure.</div>` : `<div class="sub">Needs radiator output entered for the heated rooms and a few days of gas totals.</div>`);
    h += u.fit ? `<div class="sub">Learned: about ${num(u.fit.per_hour, 1)} kWh of gas per boiler hour, from ${u.fit.days} days.</div>` : `<div class="sub">Not enough days yet to learn how much gas each boiler hour uses.</div>`;
    h += `</div>`;
    const keys = Object.keys(acs);
    if (keys.length) {
      h += `<div class="card"><h2>Air conditioners</h2>` + keys.map((k) => row(esc(u.rooms[k] || k), `${num(acs[k].kwh, 2)} kWh · ${gbp(acs[k].cost)}`, `Measured by the power sensor. About ${num(acs[k].heat, 1)} kWh of heat delivered, running ${num(acs[k].hours, 1)} h.`)).join("") +
        row("Total electricity", `${num(acKwh, 2)} kWh · ${gbp(acCost)}`, "Priced at the rate in force each minute: day, night, peak, or battery.") +
        row("Heat delivered", `${num(acHeat, 1)} kWh`, "Estimated from each unit's COP at the outside temperature.") +
        row("Same heat on gas would cost", gbp(acEq), "The heat delivered, divided by the boiler efficiency, at the gas price.") +
        row("Saving against gas", `<b style="color:${acEq - acCost >= 0 ? "var(--success-color,#4caf50)" : "var(--error-color,#db4437)"}">${acEq - acCost >= 0 ? "" : "−"}${gbp(Math.abs(acEq - acCost))}</b>`) + `</div>`;
    }
    const hm = (iso) => new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), dd = (iso) => new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" });
    const calls = (u.calls || []).filter((c) => iso(new Date(c.start)) >= from && iso(new Date(c.start)) <= to);
    const overs = []; calls.forEach((c) => Object.values(c.rooms).forEach((r) => { if (r.overrun != null) overs.push(r.overrun); }));
    h += `<div class="card"><h2>Boiler calls</h2>` + (overs.length ? row("Average overrun", `${(overs.reduce((a, b) => a + b, 0) / overs.length >= 0 ? "+" : "")}${(overs.reduce((a, b) => a + b, 0) / overs.length).toFixed(1)} °C`, "How far above its target a room's temperature ended up, within half an hour of the call ending. Large overruns suggest a smaller stop gap or a shorter run.") : "") +
      (calls.length ? calls.map((c) => {
        const mins = c.end ? Math.max(1, Math.round((new Date(c.end) - new Date(c.start)) / 60000)) : null;
        const lines = Object.entries(c.rooms).map(([k, r]) => `${esc(u.rooms[k] || k)}: called at ${r.start_cur ?? "–"} °C (target ${r.start_tgt ?? "–"})${c.end ? `, ended at ${r.end_cur ?? "–"} °C` : ""}${r.peak != null && c.end ? `, peaked ${r.peak} °C` : ""}${r.overrun != null ? ` (${r.overrun >= 0 ? "+" : ""}${r.overrun} over)` : c.end ? " (measuring…)" : ""}`).join("<br>");
        return `<div class="row" style="align-items:flex-start"><span><b>${dd(c.start)} ${hm(c.start)}</b>${c.end ? " to " + hm(c.end) + ` (${mins} min)` : " (running)"}<div class="sub">${lines || "No room was calling (frost protection)"}</div></span></div>`;
      }).join("") : `<div class="sub">No boiler calls recorded in this period yet.</div>`) + `</div>`;
    const heatK = {}; days.forEach((d) => Object.entries(d.room_heat || {}).forEach(([k, v]) => { heatK[k] = (heatK[k] || 0) + v; }));
    const gasOf = (heat) => heat / (u.boiler_eff / 100);
    const PAL = ["#4e9fe5", "#f2a33a", "#6cc070", "#d95d7c", "#9a7fd1", "#3cc4b8", "#e0d04a", "#a5826a"], colorOf = {};
    Object.keys(u.rooms).forEach((k, i) => { colorOf[k] = PAL[i % PAL.length]; });
    const roomGas = Object.entries(heatK).map(([k, v]) => [k, gasOf(v)]).sort((a, b) => b[1] - a[1]), totalGas = roomGas.reduce((t, r) => t + r[1], 0);
    if (roomGas.length && totalGas > 0) {
      h += `<div class="card"><h2>Gas by room</h2><div class="sub" style="margin-bottom:6px">Estimated from each room's radiator output and how long it called for heat.</div>` +
        roomGas.map(([k, g]) => `<div style="margin:6px 0"><div class="row" style="border:0;padding:0"><span><span style="display:inline-block;width:10px;height:10px;border-radius:2px;background:${colorOf[k]};margin-right:6px"></span>${esc(u.rooms[k] || k)}</span><span>${num(g, 1)} kWh · ${gbp(g * u.gas_price / 100)} · ${Math.round(g / totalGas * 100)}%</span></div><div style="height:8px;border-radius:4px;background:var(--divider-color,#333)"><div style="height:8px;border-radius:4px;width:${(g / roomGas[0][1] * 100).toFixed(1)}%;background:${colorOf[k]}"></div></div></div>`).join("");
      const dd2 = days.filter((d) => Object.values(d.room_heat || {}).some((v) => v > 0)).slice().reverse();
      if (dd2.length > 1) {
        const tot = (d) => Object.values(d.room_heat).reduce((a, b) => a + b, 0), mx = Math.max(...dd2.map(tot));
        h += `<div class="sub" style="margin:12px 0 4px">Per day (kWh of gas)</div><div style="display:flex;align-items:flex-end;gap:3px;height:110px">` +
          dd2.map((d) => `<div title="${esc(d.date)}: ${num(gasOf(tot(d)), 1)} kWh" style="flex:1;height:${(tot(d) / mx * 100).toFixed(1)}%;display:flex;flex-direction:column-reverse;border-radius:2px;overflow:hidden">${Object.entries(d.room_heat).filter(([, v]) => v > 0).map(([k, v]) => `<div title="${esc(u.rooms[k] || k)}: ${num(gasOf(v), 1)} kWh" style="height:${(v / tot(d) * 100).toFixed(1)}%;background:${colorOf[k]}"></div>`).join("")}</div>`).join("") +
          `</div><div class="row" style="border:0;padding:2px 0"><span class="sub">${esc(dd2[0].date)}</span><span class="sub">${esc(dd2[dd2.length - 1].date)}</span></div>`;
      }
      h += `</div>`;
    }
    const eqRooms = {}; days.forEach((d) => Object.entries(d.room_ac_eq || {}).forEach(([k, v]) => { const t = eqRooms[k] || (eqRooms[k] = { cost: 0, kwh: 0, n: 0 }); t.cost += v.cost; t.kwh += v.kwh; if ((d.room_heat || {})[k] > 0) t.n += 1; }));
    const eqOf = (k) => eqRooms[k] || { cost: 0, kwh: 0, n: 0 }, gasCost = (k) => gasOf(heatK[k] || 0) * u.gas_price / 100;
    const eqKeys = Object.keys(u.rooms).sort((a, b) => (gasCost(b) - eqOf(b).cost) - (gasCost(a) - eqOf(a).cost));
    if (eqKeys.length) {
      const per = (x, n) => gbp(x / Math.max(n, 1));
      h += `<div class="card"><h2>If you had air conditioning</h2><div class="sub" style="margin-bottom:4px">What the same heat would cost with an air conditioner in each room, against the gas it used. Per day, averaged over the days the room called for heat. Every room is listed.</div>` +
        eqKeys.map((k) => { const g = gasCost(k), a = eqOf(k).cost, n = eqOf(k).n, sv = g - a;
          if (!(heatK[k] > 0)) return row(esc(u.rooms[k] || k), `<span class="sub">no heat needed in this period</span>`, "This room has not called for heat yet, so there is nothing to compare.");
          return row(esc(u.rooms[k] || k), `gas ${per(g, n)} · AC ${per(a, n)} · <b style="color:${sv >= 0 ? "var(--success-color,#4caf50)" : "var(--error-color,#db4437)"}">${sv >= 0 ? "save " : "costs "}${per(Math.abs(sv), n)}/day</b>`, `Over ${n} day(s): gas ${gbp(g)}, air conditioner ${gbp(a)} using about ${num(eqOf(k).kwh, 1)} kWh of electricity.`); }).join("") +
        `<div class="sub" style="margin-top:6px">Assumes the efficiency (COP) table, the electricity price in force at the time (day, night, peak or battery) and the outside temperature. The COP table is still a placeholder, so treat this as a guide.</div></div>`;
    }
    const rk = Object.keys(rooms).sort((a, b) => rooms[b] - rooms[a]);
    h += `<div class="card"><h2>Rooms calling for heat</h2>` + (rk.length ? rk.map((k) => row(esc(u.rooms[k] || k), `${num(rooms[k] / 60)} h${heatK[k] ? ` · ${num(heatK[k], 1)} kWh heat · ${num(gasOf(heatK[k]), 1)} kWh gas · ${gbp(gasOf(heatK[k]) * u.gas_price / 100)}` : ""}`, heatK[k] ? "Heat is estimated from the room's radiator rating, the boiler flow temperature and the room temperature. Gas is that heat divided by the boiler efficiency, at the unit rate. Estimates, not measurements." : "")).join("") + (Object.keys(heatK).length > 1 ? row("<b>All rooms</b>", `${num(Object.values(heatK).reduce((a, b) => a + b, 0), 1)} kWh heat · ${num(gasOf(Object.values(heatK).reduce((a, b) => a + b, 0)), 1)} kWh gas · ${gbp(gasOf(Object.values(heatK).reduce((a, b) => a + b, 0)) * u.gas_price / 100)}`, "Rooms with a radiator output entered, added together.") : "") : `<div class="sub">No room has called for heat in this period.</div>`) + `</div>`;
    if (u.elec_meter) h += `<div class="card"><h2>Whole-house electricity</h2>` + row("Used", days.some((d) => d.elec_kwh != null) ? `${num(sum((d) => d.elec_kwh))} kWh` : "not reported yet", "From your electricity meter sensor, for reference.") + `</div>`;
    h += `<div class="sub" style="margin:8px 4px">Measured by Climate Control from the day it was installed. Gas and electricity totals from the meter arrive a day late.</div>`;
    v.innerHTML = h;
  }

  /* ---------- Schedules ---------- */
  _schedules(v) {
    const d = this._data, e = this._edit, r = d.rooms.find((x) => x.key === e.room);
    const en = (this._st(r.enabled_entity) || {}).state === "on", ha = (this._st(r.ha_entity) || {}).state === "on";
    const sp = this._ok(r.setpoint_entity);
    let h = `<div class="chips">${d.rooms.map((x) => `<button class="chip ${x.key === e.room ? "on" : ""}" data-act="room" data-k="${x.key}">${esc(x.name)}</button>`).join("")}</div>`;
    const cool = e.kind === "cool";
    if (r.ac && d.cooling_entity) h += `<div class="chips"><button class="chip ${cool ? "" : "on"}" data-act="kind" data-k="heat">Heating schedule</button><button class="chip ${cool ? "on" : ""}" data-act="kind" data-k="cool">Cooling schedule</button></div><div class="sub" style="margin:-4px 0 8px">${cool ? "Used only in Cooling mode. The air conditioner holds each temperature until the next step. Set a step to 0 for off, and an empty gap also means off." : "Used in Heating mode."}</div>`;
    h += `<div class="card"><div class="row"><span><b>${esc(r.name)}</b><div class="sub">${ha ? "Following this schedule" : "Schedule not active: the thermostat follows its own programme"}${sp ? ` · now ${sp.state} °C` : ""}</div></span><span style="display:flex;gap:16px;align-items:center"><span class="sub" title="Switch the whole room off or on. Off: its thermostats and air conditioner are turned off, and the room is not heated or cooled.">Enabled</span><button class="sw ${en ? "on" : ""}" data-act="flag" data-e="${r.enabled_entity}"></button><span class="sub" title="On: Climate Control runs this room from the schedule on this tab. Off: the thermostat follows its own programme (for example Wiser) and Climate Control leaves it alone.">Use this schedule</span><button class="sw ${ha ? "on" : ""}" data-act="flag" data-e="${r.ha_entity}"></button></span></div></div>`;
    h += `<div class="card"><div class="week">`;
    DAYS.forEach((day) => {
      h += `<div>${DN[day]}</div><div class="bar ${e.day === day ? "sel" : ""}" data-act="day" data-d="${day}">${segments(e.steps, day).map((s) => `<div class="seg" style="left:${(s.from / 14.4).toFixed(2)}%;width:${((s.to - s.from) / 14.4).toFixed(2)}%;background:hsl(${hue(s.temp)},60%,38%)">${s.to - s.from > 80 ? (s.temp === 0 ? "Off" : s.temp) : ""}</div>`).join("")}</div>`;
    });
    h += `<div class="axis"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div></div></div>`;
    const steps = (e.steps[e.day] || []).slice().sort((a, b) => mins(a.start) - mins(b.start));
    h += `<div class="card"><h2>${DN[e.day]} steps</h2><div class="sub" style="margin-bottom:6px">Each step runs until the next one starts. A day with no steps carries on from the previous day.</div>`;
    h += steps.map((s, i) => `<div class="row"><span>From <input type="time" data-act="stime" data-i="${i}" value="${s.start}"> set to ${cool ? `<label><input type="checkbox" data-act="soff" data-i="${i}" ${s.temp === 0 ? "checked" : ""}> Off</label> ` : ""}<input type="number" data-act="stemp" data-i="${i}" step="0.5" min="${cool ? 16 : 4}" max="30" value="${cool && s.temp === 0 ? "" : s.temp}" ${cool && s.temp === 0 ? "disabled" : ""}> °C</span><button class="bt" data-act="sdel" data-i="${i}">Delete</button></div>`).join("") || `<div class="sub">No steps for this day.</div>`;
    h += `<div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px"><button class="bt" data-act="sadd">Add step</button><button class="bt" data-act="copy" data-to="weekdays">Copy to weekdays</button><button class="bt" data-act="copy" data-to="weekend">Copy to weekend</button><button class="bt" data-act="copy" data-to="all">Copy to all days</button><span style="flex:1"></span>${e.dirty ? `<button class="bt" data-act="revert">Revert</button><button class="bt on" data-act="save">Save</button>` : `<span class="sub">Saved</span>`}</div></div>`;
    const others = d.rooms.filter((x) => x.key !== e.room), sel = this._copySel || (this._copySel = new Set());
    [...sel].forEach((k) => { if (!others.find((x) => x.key === k)) sel.delete(k); });
    if (others.length) {
      h += `<div class="card"><h2>Copy this schedule to other rooms</h2><div class="sub" style="margin-bottom:8px">Copies all seven days of <b>${esc(r.name)}</b>${e.dirty ? " as shown now, including your unsaved changes" : ""} to the rooms you tick. Their existing times are replaced.</div><div class="chips">${others.map((x) => `<button class="chip ${sel.has(x.key) ? "on" : ""}" data-act="cpsel" data-k="${x.key}">${esc(x.name)}</button>`).join("")}</div><div style="display:flex;gap:8px;flex-wrap:wrap"><button class="bt" data-act="cpall">${sel.size === others.length ? "Untick all" : "Tick all"}</button><button class="bt on" data-act="cpgo" ${sel.size ? "" : "disabled"}>Copy to ${sel.size} room${sel.size === 1 ? "" : "s"}</button></div></div>`;
    }
    v.innerHTML = h;
  }

  /* ---------- Status ---------- */
  _orphans() {
    const ents = this._hass.entities || {}, devs = this._hass.devices || {};
    const makers = new Set(), taken = new Set();
    this._data.rooms.forEach((r) => {
      this._roomDevices(r).forEach((d) => taken.add(d.id));
      r.climates.forEach((c) => { const d = devs[(ents[c] || {}).device_id]; if (d && d.manufacturer) makers.add(d.manufacturer); });
    });
    const parents = new Set(Object.values(devs).map((d) => d.via_device_id).filter(Boolean));
    const byArea = {};
    Object.values(devs).forEach((d) => {
      if (taken.has(d.id) || parents.has(d.id) || !d.area_id || !makers.has(d.manufacturer) || d.entry_type === "service") return;
      (byArea[d.area_id] = byArea[d.area_id] || []).push(d);
    });
    return Object.entries(byArea).map(([a, list]) => ({ name: ((this._hass.areas || {})[a] || {}).name || a, climates: [], sensor: null, orphan: true, devices: list }));
  }
  _roomDevices(room) {
    if (room.devices) return room.devices;
    const ents = this._hass.entities || {}, devs = this._hass.devices || {};
    const first = ents[room.climates[0]];
    let area = first && first.area_id;
    if (!area && first && first.device_id) area = (devs[first.device_id] || {}).area_id;
    const ids = new Set(), own = new Set();
    const makers = new Set();
    room.climates.forEach((c) => { const e = ents[c]; if (e && e.device_id) { ids.add(e.device_id); own.add(e.device_id); const m = (devs[e.device_id] || {}).manufacturer; if (m) makers.add(m); } });
    if (area) Object.values(devs).forEach((d) => { if (d.area_id === area && (!makers.size || makers.has(d.manufacturer))) ids.add(d.id); });
    const parents = new Set(Object.values(devs).map((d) => d.via_device_id).filter(Boolean));
    return [...ids].filter((id) => own.has(id) || !parents.has(id)).map((id) => devs[id]).filter(Boolean);
  }
  _info(room) {
    const ents = Object.values(this._hass.entities || {});
    return this._roomDevices(room).map((d) => {
      const info = { id: d.id, name: d.name_by_user || d.name || "Device", label: d.model || d.name_by_user || d.name || "Device", battery: null, signal: null, humidity: null, temp: null, settings: [], identify: null };
      ents.filter((e) => e.device_id === d.id && !e.hidden && !room.climates.includes(e.entity_id)).forEach((en) => {
        const s = this._st(en.entity_id); if (!s) return;
        if (s.state === "unavailable" && !/battery|signal|lqi|rssi/.test(en.entity_id)) return;
        const dom = en.entity_id.split(".")[0], dc = s.attributes.device_class, nm = s.attributes.friendly_name || en.entity_id;
        if (/identify/i.test(en.entity_id + nm) && (dom === "button" || dom === "switch")) { info.identify = en.entity_id; return; }
        if (dom === "sensor") {
          const better = (cur) => !cur || (!this._ok(cur) && this._ok(en.entity_id));
          if (dc === "battery" && better(info.battery)) info.battery = en.entity_id;
          else if ((dc === "signal_strength" || /lqi|rssi|signal/i.test(en.entity_id)) && better(info.signal)) info.signal = en.entity_id;
          else if (dc === "humidity" && better(info.humidity)) info.humidity = en.entity_id;
          else if (dc === "temperature" && better(info.temp)) info.temp = en.entity_id;
        } else if (dom === "switch" || dom === "number" || dom === "select") info.settings.push(en.entity_id);
      });
      return info;
    });
  }
  _cells(r) {
    const infos = this._info(r), ents = this._hass.entities || {}, devs = this._hass.devices || {};
    const num = (x) => (x === null || x === undefined || x === "" || isNaN(+x) ? null : +x);
    const lbl = (c) => { const d = devs[(ents[c] || {}).device_id]; return d ? d.model || d.name : c; };
    const th = r.climates.map((c) => ({ id: c, st: this._st(c), label: lbl(c) })).filter((x) => x.st);
    if (r.ac && this._st(r.ac)) th.push({ id: r.ac, st: this._st(r.ac), label: "Air conditioner" });
    const row = {};
    const per = (fn) => th.map((x) => { const v = fn(x.st.attributes, x.st); return v ? [...v, x.label] : null; }).filter(Boolean);
    const rs = this._ok(r.sensor);
    const cur = per((a) => { const c = num(a.current_temperature), t = num(a.temperature); return c === null ? null : [t !== null && c < t - 0.5 ? "b" : "g", c + " °C"]; });
    const vt = r.orphan ? infos.map((i) => [this._ok(i.temp), i]).filter((x) => x[0] && num(x[0].state) !== null).map((x) => ["g", x[0].state + " °C", x[1].label]) : [];
    row["Current temp"] = vt.concat(rs && num(rs.state) !== null ? [["g", rs.state + " °C", "Room sensor"]] : []).concat(cur);
    row["Target"] = per((a) => (num(a.temperature) === null ? null : [null, a.temperature + " °C"]));
    row["Mode"] = per((a, s) => (s.state === "unavailable" ? null : [s.state === "heat" ? "o" : s.state === "off" ? "w" : "g", cap(s.state)]));
    row["Action"] = per((a) => (a.hvac_action ? [a.hvac_action === "heating" ? "o" : "w", cap(a.hvac_action)] : null));
    const mst = r.method_entity ? this._st(r.method_entity) : null;
    row["Heating with"] = mst ? [[["Air conditioner", "Cooling"].includes(mst.state) ? "g" : null, mst.state]] : [];
    const hum = per((a) => (num(a.current_humidity) === null ? null : [null, Math.round(a.current_humidity) + "%"]));
    infos.forEach((i) => { const s = this._ok(i.humidity); if (s && num(s.state) !== null) hum.push([null, Math.round(s.state) + "%", i.label]); });
    row["Humidity"] = hum.slice(0, 1).map((x) => [x[0], x[1], null]);
    const bat = per((a) => (num(a.battery_level) === null ? null : [num(a.battery_level) >= 50 ? "g" : num(a.battery_level) >= 20 ? "a" : "r", Math.round(a.battery_level) + "%"]));
    const sig = [];
    infos.forEach((i) => {
      const b = this._ok(i.battery); if (b && num(b.state) !== null) { const n = num(b.state); bat.push([n >= 50 ? "g" : n >= 20 ? "a" : "r", Math.round(n) + "%", i.label]); }
      const g = this._ok(i.signal);
      if (g) { const n = num(g.state); sig.push(n !== null ? [n >= 150 ? "g" : n >= 80 ? "a" : "r", (n >= 150 ? "Good" : n >= 80 ? "Medium" : "Poor") + " (" + Math.round(n) + ")", i.label] : [/good|verygood/i.test(g.state) ? "g" : /medium/i.test(g.state) ? "a" : "r", g.state, i.label]); }
    });
    row["Battery"] = bat; row["Signal"] = sig;
    return { row, infos };
  }
  _valveWarnCard() {
    const items = [];
    this._data.rooms.forEach((r) => r.climates.forEach((e) => { const v = this._valveInfo(e), w = this._valveWarnText(v); if (w) items.push({ r, v, w }); }));
    if (!items.length) return "";
    return `<div class="card" style="border-color:#f2a33a"><h2>⚠ Valves that open later than the heat call</h2><div class="sub" style="margin-bottom:6px">A valve has a setting for how far below target the room must be before it opens. If that is larger than the heat call's start (Settings, Boiler), the boiler is called while the valve is still shut.</div>${items.map(({ r, v, w }) => `<div class="row"><span>${esc(r.name)}: ${esc(v.name)}<div class="sub">${esc(w)}</div></span><button class="bt" data-vfix="${esc(v.acc.entity)}" data-vval="${v.acc.fix}">Set to ${Math.abs(v.acc.fix)}</button></div>`).join("")}</div>`;
  }
  _status(v) {
    const d = this._data, cols = this._floorGroups(d.rooms).flatMap((g) => g.rooms).concat(this._orphans()).map((r) => ({ r, floor: r.orphan ? null : this._floorOf(r), ...this._cells(r) }));
    const labels = ["Current temp", "Target", "Mode", "Action", ...(cols.some((c) => c.r.method_entity) ? ["Heating with"] : []), "Humidity", "Battery", "Signal"];
    const fmt = (items) => items.map((x) => (x[0] ? DOT[x[0]] + " " : "") + (items.length > 1 && x[2] ? `<span class="sub">${esc(x[2])}</span> ` : "") + esc(x[1])).join("<br>");
    let h = this._valveWarnCard() + `<div class="card scroll"><table><tr><th></th>${cols.map((c, i) => `<th><button data-act="pop" data-i="${i}">${esc(c.r.name)}</button>${c.r.orphan ? '<div class="sub">view only</div>' : (c.floor ? `<div class="sub">${esc(c.floor.name)}</div>` : "")}</th>`).join("")}</tr>`;
    labels.forEach((l) => { h += `<tr><td>${l}</td>${cols.map((c) => { const x = c.row[l]; return x && x.length ? `<td>${fmt(x)}</td>` : `<td class="na">N/A</td>`; }).join("")}</tr>`; });
    h += `</table><div class="sub" style="margin-top:6px">Click a room name to change its devices' settings. Values a device does not report show N/A. Rooms with several devices list each one.</div></div>`;
    if (this._pop !== null && cols[this._pop]) {
      const c = cols[this._pop];
      h += `<div class="ov" data-act="ovl"><div class="pn"><div class="hdr"><h2>${esc(c.r.name)}</h2><button class="bt" data-act="close">Close</button></div>`;
      let any = false;
      c.infos.forEach((i) => {
        if (!i.settings.length && !i.identify) return;
        any = true; h += `<h3>${esc(i.name)}</h3>`;
        i.settings.forEach((id) => {
          const s = this._st(id); if (!s) return;
          let fn = s.attributes.friendly_name || id; if (fn.toLowerCase().startsWith(i.name.toLowerCase())) fn = fn.slice(i.name.length).trim() || fn;
          const nm = esc(fn), dom = id.split(".")[0];
          if (dom === "switch") h += `<div class="row"><span>${nm}</span><button class="sw ${s.state === "on" ? "on" : ""}" data-act="flag" data-e="${id}"></button></div>`;
          else if (dom === "number") h += `<div class="row"><span>${nm}</span><input type="number" data-act="num" data-e="${id}" step="${s.attributes.step || 0.5}" min="${s.attributes.min ?? ""}" max="${s.attributes.max ?? ""}" value="${s.state}"></div>`;
          else h += `<div class="row"><span>${nm}</span><select data-act="sel" data-e="${id}">${(s.attributes.options || []).map((o) => `<option ${o === s.state ? "selected" : ""}>${esc(o)}</option>`).join("")}</select></div>`;
        });
        if (i.identify) { const on = (this._st(i.identify) || {}).state === "on"; h += `<div style="margin-top:8px"><button class="bt" data-act="ident" data-e="${i.identify}">${on ? "Stop identifying" : "Identify (flash this device)"}</button></div>`; }
      });
      if (!any) h += `<div class="sub" style="margin-top:8px">These devices have no adjustable settings in Home Assistant.</div>`;
      h += `${c.r.orphan ? `<div class="sub" style="margin-top:10px">View only: Home Assistant offers no target temperature for ${c.infos.length > 1 ? "these devices" : "this device"}. If they belong to a room with a thermostat, give them that room's area in Home Assistant and they will appear there.</div>` : ""}<div style="display:flex;gap:8px;margin-top:14px;flex-wrap:wrap">${c.r.climates.map((cl) => `<button class="bt" data-act="info" data-e="${cl}">Open ${c.r.climates.length > 1 ? esc(cl) : "thermostat details"}</button>`).join("")}</div></div></div>`;
    }
    v.innerHTML = h;
    this._bindFix(v);
  }

  /* ---------- Settings ---------- */
  _settings(v) {
    const d = this._data, c = d.settings || {}, ac = d.ac_mode, adv = d.energy_source === "advisor";
    const sec = (id, title, note, fields) => this._secHtml(id, title, note, fields, c);
    v.innerHTML = `<div class="card"><h2>All settings live on this page</h2><div class="sub">Change a value, then press that section's Save. Saving reloads Climate Control for a few seconds. Rooms are Home Assistant areas. To move a thermostat to another room, use Move in the Radiator thermostats table.</div></div>
      ${sec("boiler", "Boiler", "How the boiler is called. A room calls it when its thermostat says it is heating.", [
        { k: "heating_mode", t: "mode", l: "Heating", tip: "Boiler only, or boiler plus air conditioners (the cheaper one heats each room)." },
        { k: "boiler_switch", t: "ent", dom: ["switch"], l: "Boiler switch", tip: "The switch that fires the boiler." },
        { k: "frost_temp", t: "num", lo: 0, hi: 15, st: 0.5, u: "°C", l: "Frost protection temperature (Away mode)", tip: "Rooms are held at this when Away mode is on." },
        { k: "on_delay_seconds", t: "num", lo: 0, hi: 600, st: 5, u: "s", l: "On delay", tip: "A room must keep its thermostat on heating this long before the boiler is called. Filters out short false heating spikes. 0 calls the boiler at once." },
        { k: "min_on_seconds", t: "num", lo: 0, hi: 1800, st: 5, u: "s", l: "Minimum on-time", tip: "Once the boiler fires it stays on at least this long." },
        { k: "min_off_seconds", t: "num", lo: 0, hi: 1800, st: 5, u: "s", l: "Minimum off-time", tip: "After switching off it will not restart until this long has passed." },
        { k: "off_delay_seconds", t: "num", lo: 0, hi: 1800, st: 5, u: "s", l: "Off delay", tip: "How long demand must be absent before the boiler starts to switch off." },
        { k: "heat_start_gap", t: "num", lo: 0, hi: 3, st: 0.1, u: "°C", l: "Start gap", tip: "How far below target a room must be before it calls the boiler. 0 means whenever its thermostat says heating." },
        { k: "heat_stop_gap", t: "num", lo: 0, hi: 3, st: 0.1, u: "°C", l: "Stop gap", tip: "How far above target a room must get before it stops calling." },
        { k: "flow_temp", t: "num", lo: 30, hi: 90, st: 1, u: "°C", l: "Boiler flow temperature", tip: "From the boiler dial. Used to estimate radiator heat output." },
        { k: "flow_drop", t: "num", lo: 5, hi: 30, st: 1, u: "°C", l: "Flow to return drop", tip: "Typical drop between flow and return temperature." },
      ])}
      ${sec("manual", "Manual changes", "What happens when someone changes a temperature by hand, or presses Boost.", [
        { k: "hold_minutes", t: "num", lo: 0, hi: 720, st: 5, u: "min", l: "Manual override hold time", tip: "A temperature set by hand is kept this long, then the room goes back to its schedule (a Wiser override is cancelled). The hold ends when this time is up, or when the room's next schedule step starts, whichever comes first. 0 = the schedule wins at once." },
        { k: "boost_delta", t: "num", lo: 0.5, hi: 6, st: 0.5, u: "°C", l: "Boost adds", tip: "How many degrees the Boost buttons add to a room's temperature." },
      ])}
      ${this._thermostatsHtml(c)}
      ${adv ? "" : sec("usage", "Gas and electricity meters", "Optional. Yesterday's totals in kWh, used to show real use and savings.", [
        { k: "gas_meter_sensor", t: "ent", dom: ["sensor"], dc: "energy", opt: 1, l: "Gas meter sensor", tip: "Yesterday's gas use in kWh." },
        { k: "electricity_meter_sensor", t: "ent", dom: ["sensor"], dc: "energy", opt: 1, l: "Electricity meter sensor", tip: "Yesterday's electricity use in kWh." },
      ])}
      ${ac ? this._sourceHtml() : ""}
      ${ac ? this._energyHtml() : ""}
      ${ac ? sec("ac", "Air conditioning", "", [
        { k: "ac_units", t: "multi", dom: ["climate"], l: "Air conditioners", tip: "Tick every climate entity that is an air conditioner. They are never treated as radiator thermostats." },
        { k: "outside_sensor", t: "ent", dom: ["sensor", "weather"], dc: "temperature", opt: 1, l: "Outside temperature", tip: "A sensor or weather entity. Decides whether the air conditioner or gas is cheaper." },
        { k: "swap_minutes", t: "num", lo: 0, hi: 120, st: 1, u: "min", l: "Minimum time between switching gas and air conditioner", tip: "Stops a room flipping back and forth." },
      ]) : ""}
      ${ac ? this._acUnitsHtml(c) : ""}
      ${ac && !adv ? sec("battery", "Home battery", "", [
        { k: "battery_enabled", t: "bool", l: "I have a home battery", tip: "When on, the cost of electricity allows for the battery." },
        { k: "battery_soc", t: "ent", dom: ["sensor"], dc: "battery", opt: 1, l: "Battery charge sensor", tip: "Battery charge in %." },
        { k: "battery_power_sensor", t: "ent", dom: ["sensor"], dc: "power", opt: 1, l: "Battery power sensor", tip: "Live battery power in watts, positive when discharging." },
        { k: "battery_max_kw", t: "num", lo: 0, hi: 50, st: 0.1, u: "kW", l: "Battery maximum output (0 = no limit)", tip: "Above this the rest comes from the grid." },
        { k: "battery_roundtrip", t: "num", lo: 50, hi: 100, st: 1, u: "%", l: "Round-trip efficiency", tip: "Energy out for each unit put in." },
        { k: "battery_reserve", t: "num", lo: 0, hi: 100, st: 1, u: "%", l: "Reserve", tip: "Charge to keep back, as a percentage." },
      ]) : ""}
      <div class="card"><div class="hdr"><h2>Thermostats without an area</h2><button class="bt" data-act="rescan">Rescan</button></div>${this._pendingHtml()}</div>
      ${this._orphanHtml()}
      <div class="card"><h2>Rooms</h2>${d.rooms.map((r) => `<div class="row"><span>${esc(r.name)}</span><span class="sub">${esc(r.climate)}</span></div>`).join("") || '<div class="sub">No rooms yet.</div>'}</div>`;
  }

  _ents(dom, dc) {
    const reg = this._hass.entities || {};
    return Object.values(this._hass.states).filter((x) => dom.includes(x.entity_id.split(".")[0]) && (!dc || x.attributes.device_class === dc || x.entity_id.startsWith("weather.")) && !(dc && (reg[x.entity_id] || {}).platform === "climate_control"))
      .map((x) => [x.entity_id, x.attributes.friendly_name || x.entity_id]).sort((p, q) => p[1].localeCompare(q[1]));
  }
  _selectHtml(attrs, list, cur, opt, multi) {
    const have = new Set(list.map((x) => x[0])), curs = multi ? (cur || []) : (cur ? [cur] : []);
    const all = list.concat(curs.filter((x) => !have.has(x)).map((x) => [x, x]));
    const sel = (id) => (multi ? curs.includes(id) : id === cur) ? " selected" : "";
    return `<select ${attrs}${multi ? ` multiple size="${Math.min(6, Math.max(2, all.length))}"` : ""} style="max-width:260px">${opt && !multi ? `<option value="">None</option>` : ""}${all.map((x) => `<option value="${esc(x[0])}"${sel(x[0])}>${esc(x[1])} (${esc(x[0])})</option>`).join("")}</select>`;
  }
  _secHtml(id, title, note, fields, c) {
    const row = (f) => {
      const tip = esc(f.tip || ""), lab = `<span title="${tip}">${esc(f.l)} <span style="opacity:.55;cursor:help">ⓘ</span></span>`;
      let inp;
      if (f.t === "num") inp = `<input data-o="${f.k}" type="number" min="${f.lo}" max="${f.hi}" step="${f.st}" value="${esc(String(c[f.k] ?? ""))}" style="width:90px"> ${esc(f.u || "")}`;
      else if (f.t === "bool") inp = `<input data-o="${f.k}" type="checkbox" ${c[f.k] ? "checked" : ""}>`;
      else if (f.t === "mode") inp = `<select data-o="${f.k}"><option value="combi"${c[f.k] === "combi" ? " selected" : ""}>Boiler only</option><option value="combi_ac"${c[f.k] === "combi_ac" ? " selected" : ""}>Boiler and air conditioners</option></select>`;
      else if (f.t === "multi") {
        const list = this._ents(f.dom, f.dc), cur = c[f.k] || [];
        inp = `<div data-o="${f.k}" data-multi="1" style="text-align:left;max-height:170px;overflow:auto">${list.map((x) => `<label style="display:block"><input type="checkbox" value="${esc(x[0])}" ${cur.includes(x[0]) ? "checked" : ""}> ${esc(x[1])}</label>`).join("")}</div>`;
      }
      else inp = this._selectHtml(`data-o="${f.k}"`, this._ents(f.dom, f.dc), c[f.k], f.opt, false);
      return `<div class="row">${lab}<span>${inp}</span></div>`;
    };
    return `<div class="card" data-sec="${id}"><h2>${esc(title)}</h2>${note ? `<div class="sub" style="margin-bottom:6px">${esc(note)}</div>` : ""}${fields.map(row).join("")}
      <div style="margin-top:12px"><button class="bt on" data-act="osave" data-sec="${id}">Save</button></div></div>`;
  }
  _areaOf(id) {
    const e = (this._hass.entities || {})[id];
    if (!e) return null;
    return e.area_id || (e.device_id && (this._hass.devices || {})[e.device_id] ? this._hass.devices[e.device_id].area_id : null) || null;
  }
  _tempSelect(attrs, thermo, cur) {
    const room = this._data.rooms.find((r) => r.climates.includes(thermo)), area = room ? room.area_id : null;
    const dev = ((this._hass.entities || {})[thermo] || {}).device_id;
    const opt = (id, name) => `<option value="${esc(id)}" title="${esc(id)}"${id === cur ? " selected" : ""}>${esc(name)}</option>`;
    const mine = [], other = [];
    this._ents(["sensor"], "temperature").forEach(([id, name]) => {
      const reg = (this._hass.entities || {})[id] || {};
      if (reg.platform === "climate_control" || /setpoint|target|outside/i.test(name + id)) return; // Climate Control's own sensors, setpoints and outdoor readings are not room thermometers
      if (dev && reg.device_id === dev) return; // the thermostat's own sensor is its own reading anyway
      (area && this._areaOf(id) === area ? mine : other).push([id, name]);
    });
    const inList = new Set(mine.concat(other).map((x) => x[0]));
    const extra = cur && !inList.has(cur) ? [[cur, cur]] : [];
    return `<select ${attrs} style="max-width:260px"><option value="">Thermostat's own</option>${mine.length ? `<optgroup label="In this room">${mine.map((x) => opt(x[0], x[1])).join("")}</optgroup>` : ""}${extra.length ? `<optgroup label="Current">${extra.map((x) => opt(x[0], x[1])).join("")}</optgroup>` : ""}<optgroup label="Other rooms">${other.map((x) => opt(x[0], x[1])).join("")}</optgroup></select>`;
  }
  /* ---------- rooms led by a room sensor: one room dial, valves as a status line ---------- */
  _roomNums(r) {
    const s = r.sensor ? this._st(r.sensor) : null, raw = s ? parseFloat(s.state) : NaN;
    const reading = isNaN(raw) ? null : Math.round((raw + (r.sensor_offset || 0)) * 10) / 10;
    const hs = r.hold_entity ? this._st(r.hold_entity) : null;
    const held = !!(hs && hs.state && !["unknown", "unavailable"].includes(hs.state) && hs.attributes.temperature !== undefined);
    const sp = parseFloat((this._st(r.setpoint_entity) || {}).state);
    return { reading, held, target: held ? hs.attributes.temperature : (isNaN(sp) ? null : sp) };
  }
  // what a valve exposes about itself: how far open, battery, and the setting for how far below target it waits before opening (any make that offers one)
  _valveInfo(e) {
    const ents = this._hass.entities || {}, me = ents[e], st = this._st(e) || { attributes: {} }, start = Number(((this._data || {}).settings || {}).heat_start_gap || 0);
    const out = { entity: e, name: st.attributes.friendly_name || e, action: st.attributes.hvac_action, open: null, battery: null };
    if (!me || !me.device_id) return out;
    for (const [id, en] of Object.entries(ents)) {
      if (en.device_id !== me.device_id) continue;
      const s = this._st(id); if (!s) continue;
      if (id.startsWith("sensor.") && /valve_opening$/.test(id)) out.open = parseFloat(s.state);
      else if (id.startsWith("sensor.") && /battery$/.test(id)) out.battery = s.state;
      else if (id.startsWith("number.") && /(accuracy|hysteresis|deadband)/.test(id)) out.acc = { entity: id, value: parseFloat(s.state), min: s.attributes.min, max: s.attributes.max, step: s.attributes.step || 0.1 };
    }
    if (out.acc && !isNaN(out.acc.value)) {
      const a = out.acc, low = Math.min(Math.abs(a.min), Math.abs(a.max)), need = Math.max(start, low), sign = a.max < 0 ? -1 : 1;
      a.mag = Math.abs(a.value); a.start = start;
      a.warn = a.mag > need + 1e-6;
      a.fix = sign * Math.round(Math.ceil(need / a.step - 1e-9) * a.step * 100) / 100;
    }
    return out;
  }
  _valveWarnText(v) {
    const a = v.acc;
    return a && a.warn ? `This valve only opens once the room is ${a.mag} °C below target, but the heat call starts at ${a.start} °C below. The valve stays shut while the room is calling. Set its opening threshold to ${Math.abs(a.fix)} °C.` : "";
  }
  _valveWarn(e) {
    const v = this._valveInfo(e), t = this._valveWarnText(v);
    return t ? `<div class="sub" style="color:#f2a33a;margin-top:4px" title="${esc(t)}">⚠ Opens ${v.acc.mag} °C below target, later than the heat call (${v.acc.start} °C) <button class="bt" data-vfix="${esc(v.acc.entity)}" data-vval="${v.acc.fix}">Set to ${Math.abs(v.acc.fix)}</button></div>` : "";
  }
  // the room dial is the same Home Assistant thermostat dial as every other room, fed a stand-in climate entity built from the room sensor
  _roomHass(x) {
    const r = x.r, n = this._roomNums(r), tgt = x._pend !== undefined && x._pend !== null ? x._pend : n.target, id = "climate.cc_room_" + r.key, h = this._hass, self = this, now = new Date().toISOString();
    const st = { entity_id: id, state: "heat", attributes: { friendly_name: r.name, current_temperature: n.reading, temperature: tgt, hvac_action: r.heat_call ? "heating" : "idle", hvac_modes: ["heat"], min_temp: 5, max_temp: 30, target_temp_step: 0.5, supported_features: 1 }, last_changed: now, last_updated: now, context: { id: "", parent_id: null, user_id: null } };
    return { ...h, states: { ...h.states, [id]: st }, callService: (d, sv, data, ...rest) => (d === "climate" && sv === "set_temperature" && data && data.entity_id === id) ? self._roomSet(x, data.temperature) : h.callService(d, sv, data, ...rest) };
  }
  _roomSet(x, temp) {
    temp = Math.min(30, Math.max(5, Math.round(Number(temp) * 2) / 2)); x._pend = temp;
    clearTimeout(x._pendT);
    x._pendT = setTimeout(async () => {
      try { await this._hass.callWS({ type: "climate_control/set_room_target", room: x.r.key, temp }); } catch (e) { window.alert("Could not set the room target: " + (e.message || e)); }
      setTimeout(() => { x._pend = null; this._ctl.update(); }, 2500);
    }, 500);
    this._ctl.update();
    return Promise.resolve();
  }
  _valveNames(r) {
    return r.climates.map((e) => { const v = this._valveInfo(e), w = this._valveWarnText(v); return `<div>${esc(v.name)}${w ? ` <span style="color:#f2a33a" title="${esc(w)}">⚠</span>` : ""}</div>`; }).join("");
  }
  _valveDetailHtml(r) {
    return r.climates.map((e) => this._valveInfo(e)).map((v) => {
      const st = v.open !== null && !isNaN(v.open) ? (v.open > 0 ? `open ${v.open}%` : "closed") : (v.action === "heating" ? "heating" : "idle"), w = this._valveWarnText(v);
      return `<div style="padding:3px 0"><span>${esc(v.name)}</span>: <b>${st}</b>${v.battery !== null ? ` · battery ${esc(v.battery)}%` : ""}${w ? `<div style="color:#f2a33a">⚠ ${esc(w)} <button class="bt" data-vfix="${esc(v.acc.entity)}" data-vval="${v.acc.fix}">Set to ${Math.abs(v.acc.fix)}</button></div>` : ""}</div>`;
    }).join("");
  }
  _bindFix(box) {
    box.querySelectorAll("button[data-vfix]").forEach((b) => b.onclick = async () => {
      if (!window.confirm(`Set this valve's opening threshold to ${Math.abs(+b.dataset.vval)} °C below target?\n\nIt is a setting on the valve itself.`)) return;
      try { await this._hass.callService("number", "set_value", { value: +b.dataset.vval }, { entity_id: b.dataset.vfix }); } catch (e) { window.alert("Could not change it: " + (e.message || e)); }
    });
  }
  _areaSelect(cur, i) {
    const areas = Object.values(this._hass.areas || {}).sort((x, y) => x.name.localeCompare(y.name));
    return `<select data-act="tarea" data-i="${i}">${areas.map((x) => `<option value="${esc(x.area_id)}" ${x.area_id === cur ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>`;
  }
  _thermostatsHtml(c) {
    const t = c.thermostats || [];
    if (!t.length) return "";
    const th = (x, tip) => `<th style="text-align:left;padding:6px 8px;font-weight:600" title="${esc(tip)}">${x}</th>`;
    return `<div class="card"><h2>Radiator thermostats</h2><div class="sub" style="margin-bottom:8px">One row per radiator thermostat. Hover a heading for what it means.</div>
      <div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse">
      <tr style="border-bottom:1px solid var(--divider-color)">${th("Thermostat", "The radiator thermostat, and the room (area) it is in.")}${th("Room (area)", "The Home Assistant area the thermostat is in. Pick another area and press Move to put it in that room.")}${th("Radiator output (W)", "Total output of the radiator at its standard rating. Used only for the gas and usage estimate (time heating multiplied by output). It does not change when the boiler is called or how the valve behaves.")}${th("Room temperature sensor (optional)", "Pick a separate thermometer to use as this room's reading. \"Thermostat's own\" means the thermostat's own reading is used. Sensors in the room come first.")}${th("Reading correction (°C)", "Added to this stat's reading when it is the room's temperature source. Put it on the room stat's own row (a Wiser room stat, for example) or on the row that chose a separate sensor. Plus number if it reads low, minus if it reads high. 0 means no correction.")}${th("Counts towards boiler calls", "Untick this for a thermostat whose heating is run by another system, such as a Wiser or Tado hub that calls the boiler itself, or a device that does not use the boiler. It keeps working on its schedule, but Climate Control will not call the boiler for it, and it is left out of boiler time and gas figures.")}<th></th></tr>
      ${t.map((x, i) => `<tr data-ti="${i}" style="border-bottom:1px solid var(--divider-color)"><td style="padding:8px"><b>${esc(x.name)}</b><div class="sub">${esc(x.entity)}</div>${this._valveWarn(x.entity)}</td>
        <td style="padding:8px">${this._areaSelect(x.area_id, i)} <button class="bt" data-act="tmove" data-i="${i}">Move</button></td>
        <td style="padding:8px"><input data-t="radiator_watts" type="number" min="0" max="10000" step="50" value="${esc(String(x.radiator_watts ?? ""))}" style="width:80px"> W</td>
        <td style="padding:8px">${this._tempSelect('data-t="temp_sensor"', x.entity, x.temp_sensor)}</td>
        <td style="padding:8px"><input data-t="sensor_offset" type="number" min="-5" max="5" step="0.1" value="${esc(String(x.sensor_offset || 0))}" style="width:70px"> °C</td>
        <td style="padding:8px;text-align:center"><input data-t="boiler_call" type="checkbox" ${x.boiler_call !== false ? "checked" : ""}></td>
        <td style="padding:8px"><button class="bt on" data-act="tsave" data-i="${i}">Save</button></td></tr>`).join("")}</table></div></div>`;
  }
  _copRow(t, c) {
    return `<tr data-cop-row><td style="padding:3px 6px"><input data-cop="t" type="number" step="1" value="${esc(String(t))}" style="width:70px"> °C</td><td style="padding:3px 6px"><input data-cop="c" type="number" step="0.01" min="0.5" value="${esc(String(c))}" style="width:70px"></td><td><button class="bt" data-act="copdel" title="Remove this row">✕</button></td></tr>`;
  }
  _acUnitsHtml(c) {
    const u = c.ac_unit_cfg || [];
    if (!u.length) return "";
    const pw = this._ents(["sensor"], "power");
    const rows = (txt) => String(txt || "").split(",").map((p) => p.split(":").map((q) => parseFloat(q))).filter((p) => p.length === 2 && !p.some(isNaN)).sort((x, y) => y[0] - x[0]);
    return u.map((x, i) => `<div class="card" data-ui="${i}"><h2>Air conditioner: ${esc(x.name)}</h2><div class="sub" style="margin-bottom:8px">${esc(x.entity)}</div>
      <div style="font-weight:600;margin:6px 0 2px">Heating efficiency (COP) by outside temperature</div>
      <div class="sub">COP is kWh of heat produced per kWh of electricity. Between rows the value is interpolated; outside the table's range gas is used.</div>
      <table style="margin:6px 0"><tr><th style="text-align:left;padding:3px 6px">Outside temperature</th><th style="text-align:left;padding:3px 6px">COP</th><th></th></tr>
      <tbody data-cop-body>${rows(x.cop_table).map((r) => this._copRow(r[0], r[1])).join("")}</tbody></table>
      <button class="bt" data-act="copadd">+ Add row</button>
      <div class="row" style="margin-top:10px"><span title="Typical electrical draw while running, used when there is no power sensor.">Typical draw while running</span><span><input data-u="ac_draw_w" type="number" min="100" max="5000" step="50" value="${esc(String(x.ac_draw_w))}" style="width:90px"> W</span></div>
      <div class="row"><span title="Optional sensor measuring this unit's real power, for example a Shelly energy meter channel.">Power sensor (optional)</span><span>${this._selectHtml('data-u="ac_power"', pw, x.ac_power, 1)}</span></div>
      <div style="margin-top:12px"><button class="bt on" data-act="usave" data-i="${i}">Save</button></div></div>`).join("");
  }

  _sourceHtml() {
    const d = this._data;
    if (d.energy_source === "advisor") return `<div class="card"><h2>Energy source</h2><div class="sub">Electricity price, gas price, solar and the battery come from Energy Advisor, live. Climate Control only reads them. The tariff and battery settings typed here earlier are kept as a fallback in case Energy Advisor stops answering.</div></div>`;
    if (d.advisor_fallback) return `<div class="card"><h2>Energy source</h2><div class="sub">Energy Advisor is installed but not answering right now, so the prices and battery settings typed on this page are being used. Check that its sensors are available.</div></div>`;
    return `<div class="card"><h2>Energy source</h2><div class="sub">Optional: Energy Advisor (gstucker-home/energy-advisor, installed through HACS) can supply the tariff, gas price, solar and battery to Climate Control and to other devices. Without it, the prices and battery settings below are used.</div></div>`;
  }

  _energyHtml() {
    const e = this._data.energy;
    if (!e) return "";
    if (this._editEnergy) return this._energyForm();
    const p = (x) => (x === null || x === undefined ? "N/A" : x.toFixed(2) + " p/kWh");
    const band = { day: "day rate", night: "night rate", peak: "peak rate", battery: "from the battery", solar: "from solar", mixed: "part battery, part grid (battery at its output limit)" }[e.band] || e.band;
    return `<div class="card"><div class="hdr"><h2>Heating costs right now</h2><button class="bt" data-act="eedit">Edit prices</button></div>
      <div class="sub" style="margin-bottom:6px">Cost of each kWh of heat in the room. Gas is the gas price divided by the boiler efficiency. The air conditioner is the electricity price divided by its COP (kWh of heat per kWh of electricity) at the current outside temperature.</div>
      <div class="row"><span>Electricity price<div class="sub">${esc(band)}</div></span><span>${p(e.electric_price)}</span></div>
      <div class="row"><span>Gas heat</span><span>${p(e.gas_cost)}</span></div>
      ${(this._data.energy_units || []).length > 1
        ? (this._data.energy_units).map((u) => `<div class="row"><span>${esc(u.name)}<div class="sub">${e.outside === null ? "no outside temperature" : "outside " + e.outside + " °C" + (u.cop ? ", COP " + u.cop : "")}</div></span><span>${p(u.ac_cost)} · ${u.cheapest === "ac" ? "use it" : "gas cheaper"}</span></div>`).join("")
        : `<div class="row"><span>Air conditioner heat<div class="sub">${e.outside === null ? "no outside temperature" : "outside " + e.outside + " °C" + (e.cop ? ", COP " + e.cop : "")}</div></span><span>${p(e.ac_cost)}</span></div>
      <div class="row"><span><b>Cheapest</b></span><span><b>${e.cheapest === "ac" ? "Air conditioner" : "Gas"}</b></span></div>`}
      ${e.reason ? `<div class="sub" style="margin-top:8px">${esc(e.reason)} Gas is used until this is fixed.</div>` : ""}
      <div class="sub" style="margin-top:8px">Rooms with an air conditioner switch to whichever is cheaper, with a short hold so they do not flip back and forth.</div></div>`;
  }

  _energyForm() {
    const c = this._data.energy_cfg || {}, tip = (k) => esc(FIELD_TIPS[k] || ""), lab = (k, label) => `<span title="${tip(k)}">${label} <span style="opacity:.55;cursor:help">ⓘ</span></span>`;
    const n = (k, label, unit, step) => `<div class="row">${lab(k, label)}<span><input data-f="${k}" type="number" step="${step}" value="${esc(String(c[k] ?? ""))}" style="width:90px" title="${tip(k)}"> ${unit}</span></div>`;
    const tm = (k, label) => `<div class="row">${lab(k, label)}<span><input data-f="${k}" type="time" value="${esc(String(c[k] || "").slice(0, 5))}" title="${tip(k)}"></span></div>`;
    const h3 = (x) => `<div style="margin:14px 0 4px;font-weight:600;border-top:1px solid var(--divider-color);padding-top:10px">${x}</div>`;
    const adv = this._data.energy_source === "advisor";
    const priceRows = adv
      ? `${h3("Boiler")}${n("boiler_efficiency", "Boiler efficiency", "%", 1)}<div class="sub" style="margin-top:6px">Electricity and gas prices and the battery come from Energy Advisor, so they are not edited here.</div>`
      : `${h3("Electricity and gas prices")}<div class="sub">Pence per kWh, from your tariffs.</div>
      ${n("gas_price", "Gas price", "p/kWh", 0.01)}${n("boiler_efficiency", "Boiler efficiency", "%", 1)}${n("rate_day", "Electricity day rate", "p/kWh", 0.01)}${n("rate_night", "Electricity night rate", "p/kWh", 0.01)}
      ${tm("night_start", "Night rate starts")}${tm("night_end", "Night rate ends")}
      ${n("rate_peak", "Electricity peak rate (0 = none)", "p/kWh", 0.01)}${tm("peak_start", "Peak rate starts")}${tm("peak_end", "Peak rate ends")}
      ${h3("Home battery")}
      <div class="row">${lab("battery_enabled", "I have a home battery")}<span><input data-f="battery_enabled" type="checkbox" title="${tip("battery_enabled")}" ${c.battery_enabled ? "checked" : ""}></span></div>
      ${n("battery_max_kw", "Battery maximum output (0 = no limit)", "kW", 0.1)}${n("battery_roundtrip", "Battery round-trip efficiency", "%", 1)}${n("battery_reserve", "Battery reserve", "%", 1)}
      <div class="sub" style="margin-top:6px" title="${tip("battery_soc")}">The battery charge and battery power sensors are set under Configure, Home battery.</div>`;
    return `<div class="card"><h2>Edit prices and settings</h2>
      <div class="sub" style="margin-bottom:6px">Hover over a setting (or its ⓘ) for what it means. Saving reloads Climate Control for a few seconds.</div>
      ${priceRows}
      ${h3("Air conditioning")}
      ${n("swap_minutes", "Minimum time between switching gas and air conditioner", "min", 1)}
      <div class="sub" style="margin-top:8px">Each air conditioner's heating COP (efficiency) table and typical draw are set under Configure, Air conditioner details.</div>
      <div class="sub" style="margin-top:6px" title="${tip("outside_sensor")}">The list of air conditioners and the outside temperature sensor are set under Configure, Air conditioning.</div>
      <div style="display:flex;gap:8px;margin-top:12px"><button class="bt on" data-act="esave">Save</button><button class="bt" data-act="ecancel">Cancel</button></div></div>`;
  }

  _pendingHtml() {
    const p = this._pending || [];
    if (!p.length) return `<div class="sub">Every thermostat is in an area, so every one is a room. To move a thermostat to another room, use Move in the Radiator thermostats table above.</div>`;
    const areas = Object.values(this._hass.areas || {}).sort((x, y) => x.name.localeCompare(y.name));
    return `<div class="sub" style="margin-bottom:8px">Rooms are Home Assistant areas. These thermostats are in no area yet, so they are not controlled. Choose the area each one is in.</div>` +
      p.map((g, i) => `<div class="row"><span>${esc(g.name)}<div class="sub">${esc(g.entity_id)}</div></span><span><select data-act="parea" data-i="${i}"><option value="">Choose area</option>${areas.map((x) => `<option value="${esc(x.area_id)}">${esc(x.name)}</option>`).join("")}</select> <button class="bt on" data-act="setarea" data-i="${i}">Set area</button></span></div>`).join("");
  }

  _orphanHtml() {
    const o = this._orphans();
    if (!o.length) return "";
    return `<div class="card"><h2>Devices without a thermostat</h2><div class="sub" style="margin-bottom:6px">These are in a Home Assistant area but have no thermostat to control, so they appear on the Status tab as view only.</div>${o.map((g) => `<div class="row"><span>${esc(g.name)}</span><span class="sub">${g.devices.map((d) => esc(d.name_by_user || d.name)).join(", ")}</span></div>`).join("")}</div>`;
  }

  /* ---------- events ---------- */
  async _toggle(id) { const s = this._st(id); if (!s) return; await this._hass.callService(id.split(".")[0], s.state === "on" ? "turn_off" : "turn_on", { entity_id: id }); }
  async _click(e) {
    if (e.target.classList && e.target.classList.contains("ov")) { this._pop = null; this._view(); return; }
    const el = e.target.closest("[data-act]"); if (!el) return;
    const a = el.dataset.act, ed = this._edit, day = () => (ed.steps[ed.day] = ed.steps[ed.day] || []);
    if (a === "tab") { this.tab = el.dataset.t; this._pop = null; this._shell(); }
    else if (a === "menu") this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
    else if (a === "tabsel") return;
    else if (a === "flag") { await this._toggle(el.dataset.e); setTimeout(() => this._view(), 500); }
    else if (a === "room") { this._pick(el.dataset.k); this._view(); }
    else if (a === "kind") { if (ed.dirty && !confirm("Discard your unsaved changes?")) return; this._edit.kind = el.dataset.k; this._pick(ed.room); this._view(); }
    else if (a === "day") { ed.day = el.dataset.d; this._view(); }
    else if (a === "sadd") { day().push({ start: "07:00", temp: ed.kind === "cool" ? 22 : 20 }); ed.dirty = true; this._view(); }
    else if (a === "sdel") { const l = (ed.steps[ed.day] || []).slice().sort((x, y) => mins(x.start) - mins(y.start)); l.splice(+el.dataset.i, 1); ed.steps[ed.day] = l; ed.dirty = true; this._view(); }
    else if (a === "copy") { const to = { weekdays: DAYS.slice(0, 5), weekend: DAYS.slice(5), all: DAYS }[el.dataset.to]; to.forEach((x) => { if (x !== ed.day) ed.steps[x] = JSON.parse(JSON.stringify(ed.steps[ed.day] || [])); }); ed.dirty = true; this._view(); }
    else if (a === "revert") { this._pick(ed.room); this._view(); }
    else if (a === "save") {
      try { await this._hass.callWS({ type: "climate_control/set_steps", room: ed.room, kind: ed.kind, steps: ed.steps }); ed.dirty = false; await this._load(); }
      catch (err) { alert("Could not save: " + (err.message || err)); }
    }
    else if (a === "pop") { this._pop = +el.dataset.i; this._view(); }
    else if (a === "close") { this._pop = null; this._view(); }
    else if (a === "ident") { const id = el.dataset.e, s = this._st(id), btn = id.startsWith("button."); await this._hass.callService(btn ? "button" : "switch", btn ? "press" : s.state === "on" ? "turn_off" : "turn_on", { entity_id: id }); setTimeout(() => this._view(), 600); }
    else if (a === "gdemo") { this._gdemo = !this._gdemo; this._view(); }
    else if (a === "grange") { this._grange = el.dataset.r; this._view(); }
    else if (a === "gmeasure") { this._gmeasure = el.dataset.m; this._view(); }
    else if (a === "period") { this._period = el.dataset.p; this._view(); }
    else if (a === "info") { this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: el.dataset.e }, bubbles: true, composed: true })); }
    else if (a === "cpsel") { const sel = this._copySel || (this._copySel = new Set()); sel.has(el.dataset.k) ? sel.delete(el.dataset.k) : sel.add(el.dataset.k); this._view(); }
    else if (a === "cpall") { const others = this._data.rooms.filter((x) => x.key !== ed.room), sel = this._copySel || (this._copySel = new Set()); if (sel.size === others.length) sel.clear(); else others.forEach((x) => sel.add(x.key)); this._view(); }
    else if (a === "cpgo") {
      const targets = this._data.rooms.filter((x) => this._copySel && this._copySel.has(x.key));
      const src = (x) => (ed.kind === "cool" ? x.cool_steps : x.steps) || {}, hasTimes = targets.filter((x) => DAYS.some((dd) => (src(x)[dd] || []).length));
      if (hasTimes.length && !confirm("Replace the existing schedule of " + hasTimes.map((x) => x.name).join(", ") + "?")) return;
      try {
        for (const t of targets) await this._hass.callWS({ type: "climate_control/set_steps", room: t.key, kind: ed.kind, steps: ed.steps });
        this._copySel.clear(); const keep = ed.dirty ? JSON.parse(JSON.stringify(ed.steps)) : null; await this._load(); if (keep) { this._edit.steps = keep; this._edit.dirty = true; } this._view();
      } catch (err) { alert("Could not copy: " + (err.message || err)); }
    }
    else if (a === "rescan") { await this._load(); this._view(); }
    else if (a === "setarea") {
      const g = this._pending[+el.dataset.i], area = (this.shadowRoot.querySelector(`[data-act="parea"][data-i="${el.dataset.i}"]`) || {}).value;
      if (!area) { alert("Choose an area first."); return; }
      try { await this._hass.callWS({ type: "climate_control/set_area", entity_id: g.entity_id, area_id: area }); this._shell(); setTimeout(() => this._load(), 6000); }
      catch (err) { alert("Could not set the area: " + (err.message || err)); }
    }
    else if (a === "tmove") {
      const t = ((this._data.settings || {}).thermostats || [])[+el.dataset.i], sel = this.shadowRoot.querySelector(`[data-act="tarea"][data-i="${el.dataset.i}"]`), area = sel && sel.value;
      if (!t || !area || area === t.area_id) { alert("Choose a different area first."); return; }
      try { await this._hass.callWS({ type: "climate_control/set_area", entity_id: t.entity, area_id: area }); setTimeout(async () => { await this._load(); this._view(); }, 6000); el.textContent = "Moving…"; }
      catch (err) { alert("Could not move it: " + (err.message || err)); }
    }
    else if (a === "eedit") { this._editEnergy = true; this._view(); }
    else if (a === "ecancel") { this._editEnergy = false; this._view(); }
    else if (a === "esave") {
      const msg = { type: "climate_control/set_energy" };
      this.shadowRoot.querySelectorAll("[data-f]").forEach((i) => { msg[i.dataset.f] = i.type === "checkbox" ? i.checked : i.type === "number" ? parseFloat(i.value) : i.value; });
      Object.keys(msg).forEach((k) => { if (typeof msg[k] === "number" && isNaN(msg[k])) delete msg[k]; });
      try { await this._hass.callWS(msg); this._editEnergy = false; this._view(); setTimeout(async () => { await this._load(); this._view(); }, 4500); }
      catch (err) { alert("Could not save: " + (err.message || err.code || err)); }
    }
    else if (a === "copadd") { el.closest("[data-ui]").querySelector("[data-cop-body]").insertAdjacentHTML("beforeend", this._copRow("", "")); this._sdirty = true; }
    else if (a === "copdel") { el.closest("[data-cop-row]").remove(); this._sdirty = true; }
    else if (a === "osave" || a === "tsave" || a === "usave") {
      const root = a === "osave" ? this.shadowRoot.querySelector(`[data-sec="${el.dataset.sec}"]`) : this.shadowRoot.querySelector(`[data-${a === "tsave" ? "ti" : "ui"}="${el.dataset.i}"]`);
      const attr = a === "osave" ? "o" : a === "tsave" ? "t" : "u", vals = {};
      root.querySelectorAll(`[data-${attr}]`).forEach((i) => {
        const k = i.dataset[attr];
        vals[k] = i.dataset.multi ? [...i.querySelectorAll("input:checked")].map((x) => x.value) : i.type === "checkbox" ? i.checked : i.multiple ? [...i.selectedOptions].map((x) => x.value) : i.type === "number" ? (i.value === "" ? null : parseFloat(i.value)) : i.value;
      });
      if (a === "usave") {
        const rows = [...root.querySelectorAll("[data-cop-row]")].map((r) => [parseFloat(r.querySelector('[data-cop="t"]').value), parseFloat(r.querySelector('[data-cop="c"]').value)]);
        if (!rows.length || rows.some((r) => r.some(isNaN))) { alert("Fill in every row of the COP table (outside temperature and COP), or remove empty rows."); return; }
        vals.cop_table = rows.sort((x, y) => y[0] - x[0]).map((r) => `${r[0]}: ${r[1]}`).join(", ");
      }
      let msg;
      if (a === "osave") { Object.keys(vals).forEach((k) => { if (vals[k] === null) delete vals[k]; }); msg = { type: "climate_control/set_options", options: vals }; }
      else if (a === "tsave") msg = { type: "climate_control/set_thermostat", entity: this._data.settings.thermostats[+el.dataset.i].entity, radiator_watts: vals.radiator_watts || null, temp_sensor: vals.temp_sensor || null, sensor_offset: vals.sensor_offset || 0, boiler_call: !!vals.boiler_call };
      else msg = { type: "climate_control/set_ac_unit", unit: this._data.settings.ac_unit_cfg[+el.dataset.i].entity, cop_table: vals.cop_table, ac_draw_w: vals.ac_draw_w, ac_power: vals.ac_power || null };
      try { await this._hass.callWS(msg); this._sdirty = false; el.textContent = "Saved, reloading…"; setTimeout(async () => { await this._load(); this._view(); }, 4500); }
      catch (err) { alert("Could not save: " + (err.message || err.code || err)); }
    }
    else if (a === "nav") { history.pushState(null, "", el.dataset.p); window.dispatchEvent(new CustomEvent("location-changed")); }
  }
  _change(e) {
    const el = e.target, a = el.dataset.act, ed = this._edit;
    if (a === "tabsel") { this.tab = el.value; this._pop = null; this._shell(); return; }
    if (el.closest && el.closest("[data-sec],[data-ti],[data-ui]")) { this._sdirty = true; return; }
    if (a === "num") { const n = parseFloat(el.value); if (!isNaN(n)) this._hass.callService("number", "set_value", { entity_id: el.dataset.e, value: n }); }
    else if (a === "sel") this._hass.callService("select", "select_option", { entity_id: el.dataset.e, option: el.value });
    else if (a === "stime" || a === "stemp" || a === "soff") {
      const l = (ed.steps[ed.day] || []).slice().sort((x, y) => mins(x.start) - mins(y.start)), s = l[+el.dataset.i]; if (!s) return;
      if (a === "stime") s.start = el.value || s.start;
      else if (a === "soff") s.temp = el.checked ? 0 : 22;
      else { let n = parseFloat(el.value); if (!isNaN(n)) { if (ed.kind === "cool") n = Math.max(16, Math.min(30, n)); s.temp = n; } }
      ed.steps[ed.day] = l; ed.dirty = true; this._view();
    }
  }
}
if (!customElements.get("climate-control-panel")) customElements.define("climate-control-panel", ClimateControlPanel);
