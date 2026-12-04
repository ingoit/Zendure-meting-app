const state = { rangeMinutes: 60 };

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(url + " -> " + res.status);
  return res.json();
}

function fmtPower(w) {
  if (w === null || w === undefined) return "–";
  if (Math.abs(w) >= 1000) return (w / 1000).toFixed(2) + " kW";
  return w.toFixed(0) + " W";
}

function fmtV(v) {
  return v === null || v === undefined ? "–" : v.toFixed(1) + " V";
}

function fmtKwh(v) {
  if (v === null || v === undefined) return "–";
  return v.toFixed(2) + " kWh";
}

function fmtTime(ts) {
  const d = new Date(ts * 1000);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return hh + ":" + mm;
}

function fmtTimeFull(ts) {
  const d = new Date(ts * 1000);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const ss = String(d.getSeconds()).padStart(2, "0");
  return hh + ":" + mm + ":" + ss;
}

function setText(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
}

function renderCards(data) {
  const m = data.measurement || {};
  setText("v-l1", fmtV(m.v_l1));
  setText("v-l2", fmtV(m.v_l2));
  setText("v-l3", fmtV(m.v_l3));
  setText("freq", m.freq ? m.freq.toFixed(2) + " Hz" : "–");

  const grid = m.p_total !== null && m.p_total !== undefined ? m.p_total : m.grid_power;
  setText("grid-power", fmtPower(grid));
  let direction = "–";
  if (grid !== null && grid !== undefined) {
    if (grid > 5) direction = "afname van het net";
    else if (grid < -5) direction = "teruglevering aan het net";
    else direction = "in balans";
  }
  setText("grid-direction", direction);

  setText("solar-power", fmtPower(m.solar_power));

  setText("soc-num", m.soc !== null && m.soc !== undefined ? m.soc.toFixed(0) + " %" : "–");
  const bar = document.getElementById("soc-bar");
  if (bar && m.soc !== null && m.soc !== undefined) bar.style.width = m.soc + "%";
  let batt = "–";
  if (m.batt_power !== null && m.batt_power !== undefined) {
    if (m.batt_power > 5) batt = "laadt met " + fmtPower(m.batt_power);
    else if (m.batt_power < -5) batt = "ontlaadt met " + fmtPower(-m.batt_power);
    else batt = "in rust";
  }
  setText("batt-power", batt);

  let home = null;
  if (m.solar_power != null && grid != null && m.batt_power != null) {
    home = m.solar_power + grid - m.batt_power;
  }
  setText("home-power", home === null ? "–" : fmtPower(home));

  const demo = document.getElementById("demo-badge");
  if (demo) demo.classList.toggle("hidden", !data.demo_mode);

  if (m.ts) setText("last-update", "laatste meting " + fmtTimeFull(m.ts));

  for (const [name, dotId] of [["p1", "status-p1"], ["battery", "status-battery"]]) {
    const dot = document.getElementById(dotId);
    if (!dot) continue;
    const st = data.status ? data.status[name] : null;
    dot.className = "status-dot " + (st && st.online ? "online" : "offline");
    dot.title = name + ": " + (st && st.online ? "online" : "offline") +
      (st && st.last_error ? " (" + st.last_error + ")" : "");
  }
}

function renderSummary(data) {
  setText("sum-import", fmtKwh(data.import_kwh));
  setText("sum-export", fmtKwh(data.export_kwh));
  setText("sum-solar", fmtKwh(data.solar_kwh));
  setText("sum-charge", fmtKwh(data.charge_kwh));
  setText("sum-discharge", fmtKwh(data.discharge_kwh));
}

function drawChart(canvas, series, opts) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth;
  const h = canvas.clientHeight;
  if (!w || !h) return;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const allPoints = series.flatMap(s => s.points);
  if (!allPoints.length) {
    ctx.fillStyle = "#8b93a3";
    ctx.font = "14px sans-serif";
    ctx.fillText("Nog geen data", 20, h / 2);
    return;
  }

  const xs = allPoints.map(p => p.x);
  const ys = allPoints.map(p => p.y).filter(v => v !== null && v !== undefined);
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  let yMin = opts.min !== undefined ? opts.min : Math.min(...ys);
  let yMax = opts.max !== undefined ? opts.max : Math.max(...ys);
  if (yMax - yMin < 1e-9) { yMin -= 1; yMax += 1; }

  const padL = 52, padR = 12, padT = 12, padB = 24;
  const iw = w - padL - padR;
  const ih = h - padT - padB;
  const X = x => padL + (xMax === xMin ? iw / 2 : (x - xMin) / (xMax - xMin) * iw);
  const Y = y => padT + ih - (y - yMin) / (yMax - yMin) * ih;

  ctx.strokeStyle = "#232936";
  ctx.fillStyle = "#8b93a3";
  ctx.font = "11px sans-serif";
  ctx.lineWidth = 1;
  const ticks = 4;
  for (let i = 0; i <= ticks; i++) {
    const yv = yMin + (yMax - yMin) * i / ticks;
    const yy = Y(yv);
    ctx.beginPath();
    ctx.moveTo(padL, yy);
    ctx.lineTo(w - padR, yy);
    ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(opts.yFmt ? opts.yFmt(yv) : yv.toFixed(1), padL - 6, yy + 4);
  }

  ctx.textAlign = "center";
  for (let i = 0; i <= 4; i++) {
    const xv = xMin + (xMax - xMin) * i / 4;
    ctx.fillText(fmtTime(xv), X(xv), h - 8);
  }

  for (const s of series) {
    ctx.strokeStyle = s.color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    let started = false;
    for (const p of s.points) {
      if (p.y === null || p.y === undefined) { started = false; continue; }
      const x = X(p.x);
      const y = Y(p.y);
      if (!started) { ctx.moveTo(x, y); started = true; }
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }
}

function yFmtPower(v) {
  return Math.abs(v) >= 1000 ? (v / 1000).toFixed(1) + "k" : v.toFixed(0);
}

function renderCharts(measurements) {
  const voltage = document.getElementById("chart-voltage");
  const power = document.getElementById("chart-power");
  const soc = document.getElementById("chart-soc");
  if (!voltage || !power || !soc) return;

  const toSeries = (field, color) => ({
    color,
    points: measurements.map(m => ({ x: m.ts, y: m[field] })),
  });

  drawChart(voltage, [
    toSeries("v_l1", "#f87171"),
    toSeries("v_l2", "#4ade80"),
    toSeries("v_l3", "#60a5fa"),
  ], { yFmt: v => v.toFixed(0) });

  const homeSeries = {
    color: "#e879f9",
    points: measurements.map(m => ({
      x: m.ts,
      y: (m.solar_power != null && m.p_total != null && m.batt_power != null)
        ? m.solar_power + m.p_total - m.batt_power
        : null,
    })),
  };
  drawChart(power, [
    toSeries("p_total", "#fbbf24"),
    toSeries("solar_power", "#4ade80"),
    toSeries("batt_power", "#60a5fa"),
    homeSeries,
  ], { yFmt: yFmtPower });

  drawChart(soc, [toSeries("soc", "#22d3ee")], { min: 0, max: 100, yFmt: v => v.toFixed(0) });
}

async function refreshLatest() {
  const data = await fetchJson("/api/latest");
  renderCards(data);
}

async function refreshHistory() {
  const data = await fetchJson("/api/history?minutes=" + state.rangeMinutes);
  renderCharts(data.measurements || []);
}

async function refreshSummary() {
  const data = await fetchJson("/api/summary");
  renderSummary(data);
}

async function refreshAll() {
  try { await refreshLatest(); } catch (e) { console.error(e); }
  try { await refreshHistory(); } catch (e) { console.error(e); }
  try { await refreshSummary(); } catch (e) { console.error(e); }
}

document.querySelectorAll(".range-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".range-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    state.rangeMinutes = parseInt(btn.dataset.minutes, 10);
    refreshHistory();
  });
});

refreshAll();
setInterval(refreshAll, 5000);
