import csv
import io
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .client import post_json
from .storage import COLUMNS

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def summarize(rows, tariffs=None):
    result = {
        "import_kwh": 0.0,
        "export_kwh": 0.0,
        "solar_kwh": 0.0,
        "charge_kwh": 0.0,
        "discharge_kwh": 0.0,
        "self_consumption_pct": None,
        "cost_eur": 0.0,
        "revenue_eur": 0.0,
    }
    if len(rows) < 2:
        return result

    def integrate(field):
        total = 0.0
        for prev, nxt in zip(rows, rows[1:]):
            dt = nxt["ts"] - prev["ts"]
            avg = ((prev[field] or 0.0) + (nxt[field] or 0.0)) / 2.0
            total += avg * dt / 3600.0 / 1000.0
        return total

    grid = integrate("p_total")
    solar = integrate("solar_power")
    batt = integrate("batt_power")
    result["import_kwh"] = round(max(grid, 0.0), 3)
    result["export_kwh"] = round(max(-grid, 0.0), 3)
    result["solar_kwh"] = round(max(solar, 0.0), 3)
    result["charge_kwh"] = round(max(batt, 0.0), 3)
    result["discharge_kwh"] = round(max(-batt, 0.0), 3)
    self_used = max(result["solar_kwh"] - result["export_kwh"], 0.0)
    if result["solar_kwh"] > 0:
        result["self_consumption_pct"] = round(self_used / result["solar_kwh"] * 100.0, 1)
    tariffs = tariffs or {}
    import_tariff = float(tariffs.get("import_eur_per_kwh") or 0.0)
    export_tariff = float(tariffs.get("export_eur_per_kwh") or 0.0)
    result["cost_eur"] = round(result["import_kwh"] * import_tariff, 2)
    result["revenue_eur"] = round(result["export_kwh"] * export_tariff, 2)
    return result


def daily(rows):
    days = {}
    for row in rows:
        key = time.strftime("%Y-%m-%d", time.localtime(row["ts"]))
        days.setdefault(key, []).append(row)
    result = []
    for key in sorted(days):
        day_rows = days[key]
        entry = {"date": key}
        entry.update(summarize(day_rows))
        powers = [r["p_total"] for r in day_rows if r["p_total"] is not None]
        socs = [r["soc"] for r in day_rows if r["soc"] is not None]
        entry["max_p_total"] = round(max(powers), 1) if powers else None
        entry["min_p_total"] = round(min(powers), 1) if powers else None
        entry["max_soc"] = round(max(socs), 1) if socs else None
        result.append(entry)
    return result


def today_start_ts():
    lt = time.localtime()
    return int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))


class Handler(BaseHTTPRequestHandler):
    poller = None
    storage = None
    config = None

    def log_message(self, *args):
        pass

    def _send_json(self, obj, code=200):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path):
        if not path.is_file():
            self._send_json({"error": "not found"}, 404)
            return
        body = path.read_bytes()
        content_type = CONTENT_TYPES.get(path.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/latest":
            self._send_json({
                "measurement": self.storage.latest(),
                "status": self.poller.status,
                "demo_mode": bool(self.config.get("demo_mode")),
                "server_time": int(time.time()),
            })
        elif path == "/api/history":
            query = parse_qs(parsed.query)
            minutes = int(query.get("minutes", ["60"])[0])
            rows = self.storage.history(int(time.time()) - minutes * 60)
            self._send_json({"measurements": rows})
        elif path == "/api/summary":
            rows = self.storage.history(today_start_ts())
            self._send_json(summarize(rows, self.config.get("tariffs")))
        elif path == "/api/daily":
            query = parse_qs(parsed.query)
            days = max(1, min(365, int(query.get("days", ["30"])[0])))
            rows = self.storage.history(int(time.time()) - days * 86400)
            self._send_json({"days": daily(rows)})
        elif path == "/api/export.csv":
            query = parse_qs(parsed.query)
            days = max(1, min(365, int(query.get("days", ["30"])[0])))
            rows = self.storage.history(int(time.time()) - days * 86400)
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=COLUMNS)
            writer.writeheader()
            for row in rows:
                writer.writerow({column: row.get(column) for column in COLUMNS})
            body = buffer.getvalue().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="zendure-export-{days}d.csv"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/actions":
            actions = {}
            for name, settings in self.config.get("devices", {}).items():
                if settings.get("actions"):
                    actions[name] = sorted(settings["actions"].keys())
            self._send_json({"actions": actions})
        elif path == "/api/raw":
            query = parse_qs(parsed.query)
            device = query.get("device", [""])[0]
            raw_path = query.get("path", ["/properties/report"])[0]
            if not raw_path.startswith("/"):
                raw_path = "/" + raw_path
            try:
                payload = self.poller.fetch_raw(device, raw_path)
                self._send_json({"device": device, "path": raw_path, "payload": payload})
            except Exception as exc:
                self._send_json({"device": device, "path": raw_path, "error": str(exc)}, 502)
        elif path == "/api/status":
            self._send_json({
                "status": self.poller.status,
                "demo_mode": bool(self.config.get("demo_mode")),
                "poll_interval_seconds": self.poller.interval,
                "server_time": int(time.time()),
            })
        elif path == "/":
            self._send_file(STATIC_DIR / "index.html")
        elif path.startswith("/static/"):
            candidate = (STATIC_DIR / path[len("/static/"):]).resolve()
            if str(candidate).startswith(str(STATIC_DIR)):
                self._send_file(candidate)
            else:
                self._send_json({"error": "forbidden"}, 403)
        else:
            self._send_json({"error": "not found"}, 404)

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/api/action":
            self._send_json({"error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            device_name = body.get("device", "")
            action = body.get("action", "")
            settings = self.config.get("devices", {}).get(device_name, {})
            spec = settings.get("actions", {}).get(action)
            device = self.poller.devices.get(device_name)
            if spec is None or device is None:
                self._send_json({"ok": False, "error": "onbekend apparaat of actie"}, 404)
                return
            result = post_json(
                device.base_url + spec.get("path", "/properties/write"),
                spec.get("payload", {}),
                device.timeout,
            )
            self._send_json({"ok": True, "device": device_name, "action": action, "response": result})
        except Exception as exc:
            self._send_json({"ok": False, "error": str(exc)}, 502)


def create_server(config, poller, storage):
    Handler.config = config
    Handler.poller = poller
    Handler.storage = storage
    host = config["server"]["host"]
    port = int(config["server"]["port"])
    return ThreadingHTTPServer((host, port), Handler)
