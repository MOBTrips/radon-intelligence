/* Radon Intelligence • no remote scripts, fonts or analytics */
const modes = [
  "Overview",
  "Monitor",
  "Forecast",
  "Exposure",
  "Ventilation",
  "Environment",
  "Accuracy",
  "Intelligence",
  "Comparison",
  "Compact",
];
const tabs = [
  "Overview",
  "Rooms",
  "Forecast",
  "Environment",
  "Ventilation",
  "Intelligence",
  "Experiments",
  "Reports",
  "Settings",
];
const hues = ["#09958b", "#6f80d5", "#bc7a35", "#b86199", "#448ac8", "#69a645"];
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (a) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        a
      ],
  );
const fmt = (v, p = 2) =>
  Number.isFinite(v) ? Number(v.toFixed(p)).toLocaleString() : "—";
const date = (v) =>
  v
    ? new Date(v * 1000).toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
const title = (s) =>
  esc(s.replaceAll("_", " ").replace(/^./, (x) => x.toUpperCase()));
const opt = (x, y, label = x) =>
  "<option " +
  (x === y ? "selected" : "") +
  ' value="' +
  esc(x) +
  '">' +
  esc(label) +
  "</option>";
const btn = (action, label, cls = "") =>
  '<button class="' + cls + '" data-do="' + action + '">' + label + "</button>";
const tile = (label, n, unit = "", hint = "") =>
  '<div class="tile"><small>' +
  esc(label) +
  "</small><strong>" +
  esc(n) +
  " <i>" +
  esc(unit) +
  "</i></strong><small>" +
  esc(hint) +
  "</small></div>";
const card = (label, inner) =>
  "<section><h3>" + esc(label) + "</h3>" + inner + "</section>";
const grid = (inner) => '<div class="grid">' + inner + "</div>";
const line = (key, v) =>
  '<div class="line"><span>' +
  esc(key) +
  "</span><b>" +
  esc(v ?? "—") +
  "</b></div>";
const download = (name, data) => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([data], { type: "application/octet-stream" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 500);
};
const css = `
:host{display:block;color:var(--primary-text-color,#16334a);font:14px/1.5 var(--ha-font-family-body,system-ui);--ink:var(--primary-text-color,#16334a);--sub:var(--secondary-text-color,#526779);--paper:var(--card-background-color,#fff);--rule:var(--divider-color,#dce5ea);--accent:light-dark(#00796e,#5dd5c3);--soft:color-mix(in srgb,var(--accent) 8%,var(--paper));--rad:16px}
*{box-sizing:border-box}main{max-width:1260px;margin:auto;padding:24px 4% 90px;container-type:inline-size}.wrap{height:100%;overflow:auto;background:var(--primary-background-color,#f4f7f9)}.small{padding:14px;background:var(--paper);border-radius:var(--ha-card-border-radius,15px);border:1px solid var(--rule)}
h1,h2,h3,p{margin:0}h1{font-size:23px;letter-spacing:-.7px;line-height:1.15}h3{font-size:16px;letter-spacing:-.3px;margin-bottom:12px}small,i{color:var(--sub);font-style:normal;font-size:12px}b,strong,.value{font-variant-numeric:tabular-nums}strong{font-size:26px;font-weight:570;letter-spacing:-1px;display:block;overflow-wrap:anywhere}strong i{letter-spacing:0}p{padding:6px 0;line-height:1.7}button,select,input{font:inherit;color:var(--ink);background:var(--paper);border:1px solid var(--rule);padding:8px 12px;border-radius:10px;max-width:100%;min-height:36px}button,select{cursor:pointer}button:hover,button.active{color:var(--accent);background:var(--soft);border-color:var(--accent)}button.primary{background:#006960;color:white}button.warn{color:#d34b37}button:disabled{opacity:.55}header,.row,.line,nav{display:flex;align-items:center;gap:8px;flex-wrap:wrap}header{gap:14px;margin-bottom:18px}header img{width:46px}.grow{flex:1}nav{flex-wrap:nowrap;overflow-x:auto;border-bottom:1px solid var(--rule);gap:6px;margin-bottom:20px}nav button{white-space:nowrap;border:0;background:none;color:var(--sub);border-bottom:3px solid transparent;border-radius:6px 6px 0 0;padding:10px 12px}section{background:var(--paper);padding:19px;border:1px solid var(--rule);border-radius:var(--rad);margin:14px 0;min-width:0;overflow-wrap:anywhere}.small section{padding:12px 0 2px;border:0;border-top:1px solid var(--rule);border-radius:0;margin-bottom:0}.grid,.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(164px,100%),1fr));gap:12px}.cols{grid-template-columns:repeat(auto-fit,minmax(min(330px,100%),1fr))}.tile{padding:13px;background:var(--soft);border-radius:12px}.line{justify-content:space-between;gap:4px 14px;border-top:1px solid var(--rule);padding:10px 0}.line span{color:var(--sub)}.line b{font-weight:550;text-align:right;max-width:100%}.room{text-align:left;font-size:15px;padding:16px;background:var(--paper);display:grid;gap:5px}.room strong{font-size:34px}.badge{font-size:12px;color:var(--accent);font-weight:600}.l1,.l2{color:#c07718}.l3,.error{color:#d34b37}.hero{background:linear-gradient(115deg,#102f49,#105967);color:white;border:0;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:20px;padding:24px}.hero strong{font-size:44px;line-height:1.25}.hero small,.hero i{color:#c5e4e6}.hero .value{font-size:22px}.legend{display:inline-flex;align-items:center;gap:7px;color:var(--sub);font-size:12px}.dot{display:inline-block;width:9px;height:9px;border-radius:9px}.plot{display:block;width:100%;height:242px;touch-action:pan-y;cursor:crosshair}.plot text{font:12px system-ui;fill:var(--sub)}.scroll{overflow:auto}table{border-collapse:collapse;min-width:100%;white-space:nowrap}td,th{text-align:right;padding:11px 9px;border-bottom:1px solid var(--rule);font-weight:450}td:first-child,th:first-child{text-align:left;padding-left:0}th{color:var(--sub);font-size:12px}a{color:var(--accent)}#notice{position:sticky;top:4px;z-index:2;color:white;font-weight:500;background:#234454;border-radius:10px;padding:14px;white-space:pre-wrap}#notice:empty{display:none}pre{font-size:12px;white-space:pre-wrap;overflow-wrap:anywhere}details{padding:8px 0}summary{cursor:pointer;font-weight:550}.metric{border-left:3px solid var(--accent);padding-left:12px;margin:8px 0}.toolbar{margin:12px 0}label{font-size:12px;color:var(--sub)}
@container (max-width:560px){.hero{gap:10px;padding:16px}.hero strong{font-size:32px}header select:only-of-type{max-width:102px}.hero .value{font-size:18px}section{padding:14px}.grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.room{font-size:13px;padding:10px}.room strong,strong{font-size:21px}h1{font-size:18px}header img{width:36px}nav button{font-size:13px}.tile{padding:10px}.plot{height:auto;min-height:124px}.plot text{font-size:19px}.plot text:nth-of-type(4),.plot text:nth-of-type(8){display:none}.grid>.room:last-child:nth-child(odd){grid-column:1/-1}.small{padding:10px}}
`;
function table(head, rows) {
  return (
    '<div class="scroll"><table><thead><tr>' +
    head.map((h) => "<th>" + esc(h) + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows
      .map(
        (row) =>
          "<tr>" +
          row.map((v) => "<td>" + esc(v ?? "—") + "</td>").join("") +
          "</tr>",
      )
      .join("") +
    "</tbody></table></div>"
  );
}
function chart(series, marks = [], events = [], cut = 0) {
  const w = 740,
    h = 205,
    x0 = 46,
    n = series.length,
    all = series.flatMap((s) => s.points),
    ts = all.map((p) => p[0]);
  if (!ts.length) return "<p>Waiting for recorded values.</p>";
  const lo = Math.min(...ts),
    hi = Math.max(...ts),
    x = (t) => x0 + ((t - lo) / Math.max(1, hi - lo)) * (w - x0 - 14);
  let content = "";
  for (const [t, r] of marks)
    if (t >= lo && t <= hi && r.power >= cut)
      content +=
        '<rect x="' +
        x(t) +
        '" width="' +
        Math.max(1, x(t + 3600) - x(t)) +
        '" y="10" height="181" fill="#0bac99" opacity=".11"/>';
  const scales = [0, 1].map(
    (idx) =>
      Math.max(
        0.1,
        ...series
          .filter((s) => +!!s.axis === idx)
          .flatMap((s) => s.points.flatMap((a) => [a[1], a[3]]))
          .filter(Number.isFinite),
      ) * 1.12,
  );
  const secondaryMin = Math.min(
    0,
    ...series
      .filter((s) => s.axis)
      .flatMap((s) => s.points.map((p) => p[1]))
      .filter(Number.isFinite),
  );
  const y = (v, a = 0) =>
    190 -
    (175 * (v - (a ? secondaryMin : 0))) / (scales[a] - (a ? secondaryMin : 0));
  for (let i = 0; i <= 4; i++) {
    let t = lo + ((hi - lo) * i) / 4;
    content +=
      '<path stroke="var(--rule)" stroke-dasharray="4 4" d="M45 ' +
      y((scales[0] * i) / 4) +
      'H730"/><text x="2" y="' +
      (4 + y((scales[0] * i) / 4)) +
      '">' +
      fmt((scales[0] * i) / 4, 2) +
      '</text><text y="215" x="' +
      x(t) +
      '" text-anchor="' +
      (i === 0 ? "start" : i === 4 ? "end" : "middle") +
      '">' +
      esc(date(t)) +
      "</text>";
  }
  for (const [t, event] of events)
    if (t >= lo && t <= hi)
      content +=
        '<path stroke="#c68a33" d="M' +
        x(t) +
        ' 10V190"><title>' +
        esc(event.note) +
        "</title></path>";
  series.forEach(({ points, axis }, i) => {
    const color = hues[i % hues.length],
      a = +!!axis;
    const band = points.filter(
      (p) => Number.isFinite(p[2]) && Number.isFinite(p[3]),
    );
    if (band.length > 1)
      content +=
        '<polygon fill="' +
        color +
        '" opacity=".13" points="' +
        [
          ...band.map((p) => x(p[0]) + "," + y(p[2])),
          ...band.reverse().map((p) => x(p[0]) + "," + y(p[3])),
        ].join(" ") +
        '"/>';
    let prev = 0;
    const path = points
      .map(([t, v]) => {
        if (!Number.isFinite(v)) {
          prev = 0;
          return "";
        }
        let op = !prev || (!series[i].sparse && t - prev > 4000) ? "M" : "L";
        prev = t;
        return op + x(t) + " " + y(v, a);
      })
      .join(" ");
    content +=
      '<path fill="none" stroke-width="2.5" stroke-linejoin="round" stroke="' +
      color +
      '" d="' +
      path +
      '"/>';
    if (points.length < 30)
      for (const [t, v] of points)
        if (Number.isFinite(v))
          content +=
            '<circle fill="' +
            color +
            '" cx="' +
            x(t) +
            '" cy="' +
            y(v, a) +
            '" r="4"><title>' +
            esc(date(t)) +
            " · " +
            fmt(v) +
            "</title></circle>";
  });
  return (
    '<div class="row">' +
    series
      .map(
        (s, i) =>
          '<span class="legend"><span class="dot" style="background:' +
          hues[i % hues.length] +
          '"></span>' +
          esc(s.label) +
          (s.axis
            ? " · separate scale " + fmt(secondaryMin) + " to " + fmt(scales[1])
            : "") +
          "</span>",
      )
      .join("") +
    '</div><svg class="plot" viewBox="-8 0 758 232" role="img" aria-label="Time series">' +
    content +
    "</svg>"
  );
}
class View extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.cfg = {};
    this.tab = "Overview";
    this.days = 7;
    this.shift = 0;
    this.hist = { points: [] };
    this.horizon = "6";
    this.overlay = "";
    this.note = "";
    this.root = this.shadowRoot;
  }
  set hass(h) {
    this.h = h;
    if (this.isConnected && !this.started) this.init();
  }
  connectedCallback() {
    if (this.h && !this.started) this.init();
  }
  disconnectedCallback() {
    clearInterval(this.timer);
    this.started = false;
  }
  setConfig(c) {
    this.cfg = c;
    this.tab = c.mode || "Overview";
    this.home = c.entry_id;
    this.room = c.monitor;
    this.d = null;
    if (this.isConnected && this.h) this.load();
  }
  getCardSize() {
    return this.tab === "Compact" ? 2 : 6;
  }
  static getConfigElement() {
    return document.createElement("radon-card-editor");
  }
  static getStubConfig() {
    return { mode: "Overview" };
  }
  async rpc(operation, parameters = {}) {
    const a = await this.h.callWS({
      type: "call_service",
      domain: "radon_intelligence",
      service: "manage",
      return_response: true,
      service_data: {
        operation,
        ...(this.home ? { entry_id: this.home } : {}),
        parameters,
      },
    });
    return a.response;
  }
  init() {
    this.started = true;
    this.load();
    this.timer = setInterval(() => {
      if (!document.hidden && !this.root.activeElement) this.load(true);
    }, 60000);
  }
  async load(full = true) {
    const seq = (this.seq = (this.seq || 0) + 1);
    try {
      if (!this.homes || !this.home) {
        this.homes = (await this.rpc("homes")).homes;
        this.home = this.home || Object.keys(this.homes)[0];
      }
      if (!this.home)
        throw Error("Add a Radon Intelligence configuration first.");
      const d = await this.rpc("snapshot");
      if (seq !== this.seq) return;
      this.d = d;
      this.room = d.rooms[this.room] ? this.room : Object.keys(d.rooms)[0];
      this.mult =
        this.cfg.unit === "Bq/m³" || (!this.cfg.unit && d.units === "Bq/m³")
          ? 37
          : 1;
      this.unit = this.mult === 37 ? "Bq/m³" : "pCi/L";
      if (full || !this.hist.points.length) {
        const until = d.now - Math.round(this.shift * 86400);
        this.hist = await this.rpc("history", {
          from: until - Math.round(this.days * 86400),
          until,
        });
      }
      if (this.tab === "Reports" || this.tab === "Experiments")
        this.records = (
          await this.rpc("records", {
            kind: this.tab === "Reports" ? "report" : "result",
          })
        ).records;
      if (this.tab === "Intelligence" || this.tab === "Accuracy")
        this.compare = (await this.rpc("compare")).models;
      if (seq === this.seq) this.render();
    } catch (e) {
      this.root.innerHTML =
        "<style>" +
        css +
        "</style><section>" +
        esc(e.message || "Administrator access is required.") +
        "</section>";
    }
  }
  format(v) {
    return fmt(this.val(v), this.mult === 1 ? 2 : 1);
  }
  val(v) {
    return Number.isFinite(v) ? v * this.mult : null;
  }
  picker() {
    return (
      '<select aria-label="Room" id="room">' +
      Object.entries(this.d.rooms)
        .map(([k, r]) => opt(k, this.room, r.name))
        .join("") +
      "</select>"
    );
  }
  history() {
    let series = Object.entries(this.d.rooms)
      .filter(
        ([id]) =>
          !["Rooms", "Monitor", "Exposure"].includes(this.tab) ||
          id === this.room,
      )
      .map(([id, r]) => ({
        label: r.name + " · " + this.unit,
        points: this.hist.points.map(([t, row]) => [t, this.val(row[id])]),
      }));
    if (this.overlay)
      series.push({
        axis: true,
        label: title(this.overlay),
        points: this.hist.points.map(([t, r]) => [t, r[this.overlay]]),
      });
    return card(
      "Recorded concentrations",
      '<div class="row toolbar">' +
        btn("older", "‹") +
        [1, 7, 30, 90]
          .map((n) => btn(n, n + "d", this.days === n ? "active" : ""))
          .join("") +
        btn("newer", "›") +
        btn("zoom", "＋") +
        btn("out", "−") +
        '<select aria-label="Overlay" id="overlay">' +
        opt("", this.overlay, "Overlay") +
        Object.keys(this.d.environment)
          .map((k) => opt(k, this.overlay, title(k)))
          .join("") +
        "</select>" +
        btn("csv", "CSV") +
        "</div>" +
        chart(
          series,
          this.hist.points,
          Object.entries(this.d.events),
          this.d.watts || 10,
        ) +
        '<small>Drag to pan. Shift-scroll to zoom. Hourly means · shaded hours indicate power at or above the running threshold. Amber lines mark home events.</small><details><summary>Date range</summary><div class="row"><input id="from" type="date"><input id="until" type="date">' +
        btn("range", "Apply range") +
        "</div></details>",
    );
  }
  overview(compact = false) {
    let d = this.d,
      h = d.home,
      v = d.ventilation;
    const hero =
      '<section class="hero"><div><small>Highest reported · ' +
      esc(h.highest || "Waiting") +
      "</small><strong>" +
      this.format(h.value) +
      " <i>" +
      this.unit +
      "</i></strong><small>" +
      h.count +
      " of " +
      h.total +
      ' reporting · mixed measurement windows</small></div><div><small>Forecast peak</small><div class="value">' +
      this.format(h.peak) +
      " " +
      this.unit +
      '</div></div><div><small>Ventilation</small><div class="value">' +
      esc(v.mode) +
      "</div><small>" +
      esc(v.reason) +
      "</small></div></section>";
    if (compact) return hero;
    return (
      hero +
      grid(
        Object.entries(d.rooms)
          .map(
            ([k, r]) =>
              '<button class="room" data-room="' +
              esc(k) +
              '"><b>' +
              esc(r.name) +
              "</b><small>" +
              esc(r.floor) +
              " · " +
              (r.window ? r.window + "h average" : "Latest") +
              "</small><strong>" +
              this.format(r.value) +
              " <i>" +
              this.unit +
              '</i></strong><span class="badge l' +
              r.severity +
              '">' +
              esc(
                r.value == null ? "Missing · last status " + r.level : r.level,
              ) +
              (r.rising ? " ↗ Rising" : "") +
              "</span><small>" +
              esc(
                r.advisory
                  ? "Forecast advisory"
                  : r.unusual
                    ? "Unusual increase"
                    : r.sustained
                      ? "Sustained watch"
                      : "6h forecast " + this.format(r.forecast?.[6]?.value),
              ) +
              "</small></button>",
          )
          .join(""),
      ) +
      this.history() +
      card(
        "Coverage by floor",
        Object.entries(d.floors)
          .map(([k, f]) =>
            line(
              k,
              f.count +
                "/" +
                f.total +
                " · " +
                (f.highest || "No data") +
                (f.shared_rise ? " · shared rise" : ""),
            ),
          )
          .join(""),
      ) +
      card(
        "Current decision",
        line("Demand", v.reason) +
          line(
            "Supported duration",
            v.runtime
              ? v.runtime + " min"
              : "Insufficient evidence within limits",
          ) +
          line("Restrictions", v.block || "None reported") +
          line("Learning", d.learning) +
          "<small>Short-term readings and forecasts cannot establish safety. Review sustained averages and local testing guidance.</small>",
      )
    );
  }
  render() {
    const d = this.d,
      r = d.rooms[this.room],
      v = d.ventilation,
      p = this.panel,
      t = this.tab;
    const offset = this.root.querySelector(".wrap")?.scrollTop || 0;
    const pick = this.picker();
    let view = "";
    const pairs = (obj) =>
      Object.entries(obj || {})
        .map(([k, x]) => line(title(k), typeof x === "number" ? fmt(x, 3) : x))
        .join("");
    const reports = () =>
      Object.entries(this.records || {})
        .reverse()
        .map(
          ([k, x]) =>
            "<details><summary>" +
            esc(date(k) + " · " + (x.kind || x.type)) +
            "</summary><p>" +
            esc(x.text || JSON.stringify(x)) +
            "</p></details>",
        )
        .join("") || "No saved reports yet.";
    if (t === "Overview" || t === "Compact")
      view = this.overview(t === "Compact");
    if (t === "Comparison") view = this.history();
    if (["Rooms", "Monitor", "Exposure"].includes(t)) {
      view =
        pick +
        card(
          r.name,
          grid(
            tile(
              "Latest",
              this.format(r.value),
              this.unit,
              r.window + "h source window",
            ) +
              tile(
                "Status",
                r.level,
                "",
                r.value == null ? "Data unavailable" : "Measured",
              ) +
              tile(
                "Occupied mean",
                this.format(r.occupied),
                this.unit,
                (r.occupied_hours || 0) + " observed hours",
              ) +
              tile(
                "Source age",
                fmt(r.age, 0),
                "s",
                r.drift ? "Baseline shift" : "Latest report",
              ),
          ),
        ) +
        card(
          "Exposure history",
          table(
            ["Period", this.unit, "Coverage"],
            Object.entries(r.averages || {}).map(([k, x]) => [
              title(k),
              this.format(x.value),
              fmt(x.coverage * 100, 1) + "%",
            ]),
          ),
        ) +
        this.history();
    }
    if (t === "Forecast") {
      const f = Object.entries(r.forecast || {});
      view =
        pick +
        card(
          "Expected monitor readings",
          chart([
            {
              label: r.name + " · " + this.unit,
              sparse: true,
              points: [
                [r.issued, this.val(r.value)],
                ...f.map(([h, q]) => [
                  q.due,
                  this.val(q.value),
                  this.val(q.low),
                  this.val(q.high),
                ]),
              ].filter((a) => a[0]),
            },
          ]) +
            table(
              ["Ahead", this.unit, "90% range", "Watch chance", "Model"],
              f.map(([h, q]) => [
                h + " h",
                this.format(q.value),
                q.low == null
                  ? "—"
                  : this.format(q.low) + " – " + this.format(q.high),
                q.probability == null ? "—" : fmt(q.probability * 100, 1) + "%",
                q.model,
              ]),
            ) +
            "<p>Issued " +
            date(r.issued) +
            ". Shading uses historical residuals where coverage is sufficient. Missing estimates are omitted.</p>",
        ) +
        grid(
          tile(
            "Sampled peak",
            this.format(r.peak),
            this.unit,
            date(r.peak_time),
          ) +
            tile("Overnight", this.format(r.overnight), this.unit) +
            tile("24h projection", this.format(r.day_mean), this.unit) +
            tile("Above watch", fmt(r.hours_above), "h"),
        );
    }
    if (t === "Environment")
      view =
        card(
          "Environmental inputs",
          pairs(d.environment) +
            "<small>°C · % RH · hPa · m/s · ppm · CFM · W</small>",
        ) +
        card(
          "Moisture",
          line("Indoor", fmt(v.indoor_ah) + " g/m³") +
            line("Outdoor", fmt(v.outdoor_ah) + " g/m³"),
        ) +
        this.history();
    if (t === "Ventilation" || t === "Experiments") {
      view =
        card(
          "Ventilation decision",
          line("Mode", v.mode) +
            line(
              "Owner",
              v.armed
                ? "Native control armed"
                : v.external
                  ? "External automation"
                  : "No native control",
            ) +
            line("Demand", v.reason) +
            line(
              "Supported duration",
              v.runtime
                ? v.runtime + " min"
                : "Insufficient evidence within limits",
            ) +
            line("Restrictions", v.block || "None reported") +
            line("Override", v.hold || "None") +
            line("Switch", v.on == null ? "Unknown" : v.on ? "On" : "Off") +
            line("Electrical draw", fmt(v.power) + " W") +
            line("HVAC airflow", fmt(d.environment.airflow) + " CFM") +
            "<p>Power and blower data cannot verify outside air exchange.</p>" +
            (p
              ? '<div class="row"><select id="mode">' +
                d.mode_options
                  .filter((m) => m !== "Experiment")
                  .map((m) => opt(m, v.mode))
                  .join("") +
                "</select>" +
                btn("mode", "Apply mode") +
                btn("stop", "Disarm / cancel", "warn") +
                btn("simulate", "Replay rules") +
                "</div>"
              : ""),
        ) +
        card(
          "Matched observations",
          pick +
            table(
              [
                "Run group",
                "Pairs",
                "Change · " + this.unit,
                "Margin",
                "Finding",
              ],
              Object.entries(r.effects || {}).map(([k, s]) => [
                k + " h",
                s.n,
                this.format(s.delta),
                this.format(s.margin),
                s.evidence,
              ]),
            ) +
            "<p>Estimates compare changes after starts with similar off periods. These comparisons cannot prove causation.</p>",
        ) +
        card(
          "Scenario estimates",
          table(
            [
              "Observed group",
              "3h reference",
              "Adjusted · " + this.unit,
              "Pairs",
            ],
            Object.entries(r.scenarios || {}).map(([k, x]) => [
              k + " h",
              this.format(x.reference),
              this.format(x.association_adjusted) +
                " ± " +
                this.format(x.association_margin),
              x.n,
            ]),
          ) +
            "<small>Historical differences applied to the forecast. Margins describe group differences only. No estimate without matched evidence.</small>",
        ) +
        card(
          "Demand target review",
          r.target_review
            ? line(
                "Alternative target",
                this.format(r.target_review.alternative) + " " + this.unit,
              ) +
                line(
                  "Extra flags preceding watch in 3 h",
                  r.target_review.captured + " of " + r.target_review.extra,
                ) +
                line("Historical pairs", r.target_review.pairs) +
                "<p>" +
                (r.target_review.consider
                  ? "Review this lower target in monitoring mode."
                  : "Keep the current target pending stronger evidence.") +
                " This compares thresholds only. It cannot predict the effect of a run. Settings remain unchanged.</p>"
            : "<p>Insufficient short-window history or watch crossings to compare a lower target.</p>",
        ) +
        card("Last 30 days", pairs(v.energy));
      if (t === "Experiments")
        view +=
          card(
            "One supervised run",
            '<p>Requires commissioned equipment, independent safeguards and individual confirmation. Stop immediately if conditions change.</p><div class="row"><select id="experiment">' +
              [
                "Runtime",
                "Delay",
                "Rebound",
                "Airflow",
                "Moisture",
                "Season",
                "Pre-bedtime",
                "Efficiency",
              ]
                .map((x) => opt(x, "Runtime"))
                .join("") +
              '</select><input id="minutes" type="number" value="30" min="1" max="720" aria-label="Minutes">' +
              btn("start", "Review run") +
              "</div>" +
              line("Time limit", date(v.experiment)),
          ) + card("Completed runs", reports());
    }
    if (["Intelligence", "Accuracy"].includes(t)) {
      let a = this.compare?.[this.room] || {},
        series = this.hist.curves?.[this.room]?.[this.horizon] || [];
      view =
        pick +
        card(
          "Predicted and observed",
          '<select id="horizon">' +
            [1, 3, 6, 12, 24]
              .map((h) => opt(String(h), this.horizon, h + "h"))
              .join("") +
            "</select>" +
            chart(
              ["Issued", "Measured"].map((label, i) => ({
                label,
                points: series.map((x) => [x[0], this.val(x[i + 1])]),
              })),
            ) +
            table(
              [
                "Horizon",
                "Live n",
                "MAE",
                "Hold last",
                "Seasonal",
                "Misses",
                "False alarms",
                "Coverage",
              ],
              Object.entries(r.live || {}).map(([k, m]) => [
                k + " h",
                m.n,
                this.format(m.mae),
                this.format(m.persistence),
                this.format(m.seasonal),
                m.miss,
                m.false,
                m.coverage == null ? "—" : fmt(m.coverage * 100) + "%",
              ]),
            ),
        ) +
        card(
          "Historical evaluation",
          table(
            [
              "Ahead",
              "Model",
              "n",
              "MAE",
              "Hold last",
              "Seasonal",
              "Range coverage",
              "Audit n",
            ],
            Object.entries(a).map(([k, m]) => [
              k + "h",
              m.model,
              m.scores[m.model].n,
              this.format(m.scores[m.model].mae),
              this.format(m.scores.persistence.mae),
              this.format(m.scores.seasonal.mae),
              m.coverage == null ? "—" : fmt(m.coverage * 100) + "%",
              m.audit_n,
            ]),
          ) +
            "<small>Mean absolute error in " +
            this.unit +
            " · hourly historical targets. Last trained " +
            date(d.trained) +
            "</small>",
        ) +
        card(
          "Associated changes six hours earlier",
          table(
            ["Factor", "Correlation", "Pairs"],
            (r.factors || []).map((f) => [title(f.factor), f.r, f.n]),
          ),
        ) +
        card(
          "Ask about your home",
          '<div class="row"><input class="grow" id="question" placeholder="Why is the ERV off?">' +
            btn("ask", "Ask locally") +
            "</div>" +
            (d.provider
              ? "<details><summary>Optional AI topic selection · " +
                esc(d.provider) +
                "</summary><pre>" +
                esc(JSON.stringify(d.preview, null, 2)) +
                "</pre>" +
                btn("ai", "Send previewed aggregates") +
                "</details>"
              : ""),
        );
    }
    if (t === "Reports")
      view = card(
        "Local reports",
        btn("report", "Generate summary") + reports(),
      );
    if (t === "Settings")
      view =
        card(
          "Settings and data quality",
          (d.checks || [])
            .map((x) => '<p class="metric">' + esc(x) + "</p>")
            .join("") +
            line("Profile", d.profile) +
            line("Sensitivity", d.sensitivity) +
            line("Learning", d.learning) +
            line("AI task", d.provider || "Disabled") +
            (d.provider ? btn("revoke", "Revoke AI consent", "warn") : "") +
            line("Commissioned", d.commissioned ? "Yes" : "No") +
            '<a href="/config/integrations/integration/radon_intelligence">Configure sensors and options</a>' +
            Object.values(d.rooms)
              .map((x) =>
                line(
                  x.name,
                  (x.hours || 0) +
                    " h · " +
                    (x.value == null ? "Check source" : "Reporting"),
                ),
              )
              .join("") +
            "<details><summary>Source mapping</summary>" +
            pairs(d.mapping) +
            "</details>",
        ) +
        card(
          "Storage impact",
          line(
            "All integration databases",
            fmt(d.storage.bytes / 1e6) +
              " / " +
              fmt(d.storage.cap / 1e6) +
              " MB",
          ) +
            line(
              "Growth since oldest available snapshot this week",
              fmt(d.storage.growth / 1e6) + " MB",
            ) +
            line("Latest automatic backup", fmt(d.backup_gb) + " GB") +
            pairs(
              Object.fromEntries(
                Object.entries(d.storage.payload || {}).map(([k, v]) => [
                  k,
                  fmt(v / 1e6, 3) + " MB",
                ]),
              ),
            ) +
            "<small>Compressed payloads exclude file overhead. Keep archives private.</small>",
        ) +
        card(
          "Maintenance",
          '<div class="row">' +
            pick +
            btn("relearn", "Retrain room") +
            btn("learn", "Retrain all") +
            btn("event", "Record event") +
            btn("exclude", "Exclude period") +
            '</div><div class="row toolbar">' +
            btn("export", "Save settings") +
            btn("full", "Full archive") +
            '<label>Import <input type="file" id="import" accept=".json"></label></div><div class="row"><select id="reset">' +
            ["history", "usage", "forecast", "ventilation", "all"]
              .map((k) => opt(k, "history"))
              .join("") +
            "</select>" +
            btn("reset", "Reset…", "warn") +
            "</div>",
        ) +
        card(
          "Home events",
          Object.entries(d.events)
            .map(([k, x]) => line(date(k), x.note))
            .join(""),
        );
    this.root.innerHTML =
      "<style>" +
      css +
      '</style><div class="' +
      (p ? "wrap" : "") +
      '"><main class="' +
      (p ? "" : "small") +
      '"><header><img alt="" src="/radon-assets/mark.svg"><div class="grow"><h1>' +
      esc(this.cfg.title || "Radon Intelligence") +
      "</h1><small>" +
      esc(this.homes?.[this.home] || "Home") +
      " · " +
      date(d.now) +
      "</small></div>" +
      (p
        ? '<select id="home" aria-label="Home">' +
          Object.entries(this.homes || {})
            .map(([k, x]) => opt(k, this.home, x))
            .join("") +
          "</select><ha-menu-button></ha-menu-button>"
        : "") +
      "</header>" +
      (p
        ? "<nav>" +
          tabs.map((x) => btn(x, x, t === x ? "active" : "")).join("") +
          "</nav>"
        : "") +
      '<div role="status" id="notice">' +
      esc(this.note) +
      "</div>" +
      view +
      "</main></div>";
    if (offset) this.root.querySelector(".wrap").scrollTop = offset;
    const menu = this.root.querySelector("ha-menu-button");
    if (menu) menu.hass = this.h;
    const nav = this.root.querySelector("nav");
    if (nav) {
      const active = nav.querySelector(".active");
      if (active)
        nav.scrollLeft = Math.max(0, active.offsetLeft - nav.clientWidth / 2);
    }
    this.root.querySelector("main").onclick = (e) =>
      this.handle(e.target.closest("button")?.dataset);
    this.root.querySelector("main").onchange = (e) => this.change(e.target);
    const plot = this.root.querySelector(".plot");
    if (plot && this.root.querySelector("#overlay")) {
      let start;
      plot.onpointerdown = (e) => {
        start = e.clientX;
        plot.setPointerCapture(e.pointerId);
      };
      plot.onpointerup = (e) => {
        if (Math.abs(e.clientX - start) > 28) {
          this.shift = Math.max(
            0,
            this.shift + ((e.clientX - start) / plot.clientWidth) * this.days,
          );
          this.load();
        }
      };
      plot.onwheel = (e) => {
        if (e.ctrlKey || e.shiftKey) {
          e.preventDefault();
          this.days = Math.max(
            0.25,
            Math.min(180, this.days * (e.deltaY > 0 ? 1.3 : 0.75)),
          );
          this.load();
        }
      };
    }
  }
  value(id) {
    return this.root.getElementById(id)?.value;
  }
  async change(el) {
    if (el.id === "import" && el.files[0]) {
      try {
        const data = JSON.parse(await el.files[0].text());
        const rename = {};
        for (const source of data.settings.monitors)
          if (!this.h.states[source]) {
            const target = prompt("Replacement entity for " + source);
            if (!target) return;
            rename[source] = target;
          }
        const remap = (x) =>
          typeof x === "string"
            ? rename[x] || x
            : Array.isArray(x)
              ? x.map(remap)
              : x && typeof x === "object"
                ? Object.fromEntries(
                    Object.entries(x).map(([k, v]) => [
                      rename[k] || k,
                      remap(v),
                    ]),
                  )
                : x;
        if (
          confirm(
            "Replace this home’s configuration and any included history? Export a recovery copy first. Control and external AI will be disabled.",
          )
        ) {
          const params = { confirm: true };
          if (data.archive?.length) {
            const rows = data.archive;
            delete data.archive;
            for (let offset = 0; offset < rows.length; offset += 500) {
              const page = rows.slice(offset, offset + 500);
              const result = await this.rpc("stage", {
                confirm: true,
                offset,
                rows: Object.keys(rename).length ? remap(page) : page,
              });
              if (result.count !== offset + page.length)
                throw Error("Archive transfer interrupted");
            }
            params.staged_count = rows.length;
          }
          await this.rpc("restore", { ...params, data: remap(data) });
        }
      } catch (e) {
        this.notify(e.message);
      }
      return;
    }
    if (["home", "room", "overlay", "horizon"].includes(el.id)) {
      this[el.id] = el.value;
      this.load();
    }
  }
  notify(text) {
    this.note = text;
    this.root.getElementById("notice").textContent = text;
  }
  async handle(a) {
    if (!a) return;
    const op = a.do;
    this.note = "";
    try {
      if (a.room) {
        this.room = a.room;
        this.tab = "Rooms";
      } else if (tabs.includes(op)) this.tab = op;
      else if (["1", "7", "30", "90"].includes(op)) {
        this.days = +op;
        this.shift = 0;
      } else if (op === "older") this.shift += this.days;
      else if (op === "newer") this.shift = Math.max(0, this.shift - this.days);
      else if (op === "zoom") this.days = Math.max(0.25, this.days / 2);
      else if (op === "out") this.days = Math.min(180, this.days * 2);
      else if (op === "range") {
        const a = Date.parse(this.value("from") + "T00:00"),
          b = Date.parse(this.value("until") + "T00:00");
        if (!(a < b && b - a <= 180 * 86400000))
          throw Error("Select between 1 and 180 days.");
        this.days = (b - a) / 86400000;
        this.shift = Math.max(0, (this.d.now - b / 1000) / 86400);
      } else if (op === "csv") {
        const keys = [
          ...new Set(this.hist.points.flatMap((x) => Object.keys(x[1]))),
        ];
        download(
          "radon-hours.csv",
          [
            ["UTC", ...keys],
            ...this.hist.points.map(([t, r]) => [
              new Date(t * 1000).toISOString(),
              ...keys.map((k) => r[k]),
            ]),
          ]
            .map((x) => x.join(","))
            .join("\n"),
        );
        return;
      } else if (op === "ask" || op === "ai") {
        this.notify(
          (
            await this.rpc("ask", {
              question: this.value("question"),
              enhance: op === "ai",
              preview: this.d.preview,
            })
          ).text,
        );
        return;
      } else if (op === "export" || op === "full") {
        const data = await this.rpc("export");
        if (op === "full") {
          data.archive = [];
          let cursor = ["", -1];
          while (cursor) {
            const page = await this.rpc("archive_page", { cursor });
            data.archive.push(...page.rows);
            cursor = page.next;
          }
        }
        download("radon-private.json", JSON.stringify(data));
        return;
      } else if (op === "event" || op === "exclude") {
        const note = prompt("Describe the home change or exclusion");
        if (!note) return;
        const p = { note };
        if (op === "exclude") {
          p.from = Date.parse(prompt("From (ISO date with time zone)")) / 1000;
          p.until =
            Date.parse(prompt("Until (ISO date with time zone)")) / 1000;
        }
        await this.rpc("event", p);
      } else if (op === "simulate") {
        const r = await this.rpc("simulate");
        this.note =
          "Historical demand replay • hourly, no causal estimate. " +
          Object.entries(r)
            .map(([k, v]) => title(k) + " " + v)
            .join(" · ");
      } else if (op === "reset") {
        const kind = this.value("reset");
        if (
          !confirm(
            "Export first. This permanently clears " +
              kind +
              " data for this home. Continue?",
          )
        )
          return;
        await this.rpc("reset", { kind, confirm: true });
        this.notify("Reloading. Refresh in a few seconds.");
        return;
      } else if (op === "start" || op === "mode") {
        const mode = op === "start" ? "Experiment" : this.value("mode"),
          minutes = Number(this.value("minutes")),
          experiment = this.value("experiment");
        if (
          !confirm(
            "Apply " +
              mode +
              (op === "start"
                ? " • " + experiment + " for " + minutes + " minutes"
                : "") +
              "? This can operate physical equipment. Verify interlocks, current conditions, limits and sole ownership.",
          )
        )
          return;
        await this.rpc("mode", {
          mode,
          confirm: true,
          minutes,
          experiment: experiment || "",
        });
      } else if (op === "revoke") {
        await this.rpc("revoke");
        this.notify("Consent revoked. This home is reloading.");
        return;
      } else if (op === "stop") await this.rpc("stop");
      else if (op === "report") await this.rpc("report");
      else if (op === "learn" || op === "relearn") {
        await this.rpc("relearn", op === "learn" ? {} : { room: this.room });
        this.note = "Retraining queued.";
      }
      await this.load();
    } catch (e) {
      this.notify(e.message || "Unable to complete this action.");
    }
  }
}
class Panel extends View {
  constructor() {
    super();
    this.panel = true;
  }
}
class Editor extends HTMLElement {
  setConfig(c) {
    this.c = c;
    this.innerHTML =
      '<label>View <select id="mode">' +
      modes.map((k) => opt(k, c.mode)).join("") +
      "</select></label><br>" +
      ["entry_id", "monitor", "title"]
        .map(
          (k) =>
            "<label>" +
            title(k) +
            ' <input id="' +
            k +
            '" value="' +
            esc(c[k]) +
            '"></label><br>',
        )
        .join("") +
      '<label>Units <select id="unit">' +
      ["Auto", "pCi/L", "Bq/m³"].map((k) => opt(k, c.unit)).join("") +
      "</select></label>";
    this.onchange = (e) => {
      this.c = { ...this.c, [e.target.id]: e.target.value };
      this.dispatchEvent(
        new CustomEvent("config-changed", {
          detail: { config: this.c },
          bubbles: true,
          composed: true,
        }),
      );
    };
  }
}
if (!customElements.get("radon-intelligence-card")) {
  customElements.define("radon-intelligence-panel", Panel);
  customElements.define("radon-intelligence-card", View);
  customElements.define("radon-card-editor", Editor);
  (window.customCards ??= []).push({
    type: "radon-intelligence-card",
    name: "Radon Intelligence",
    description: "Room trends, ventilation and validated forecasts.",
  });
}
