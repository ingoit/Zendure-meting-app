import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def summarize(rows):
    result = {
        "import_kwh": 0.0,
        "export_kwh": 0.0,
        "solar_kwh": 0.0,
        "charge_kwh": 0.0,
        "discharge_kwh": 0.0,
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
            self._send_json(summarize(rows))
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
                "cloud_debug": {
                    "enabled": bool(self.config.get("cloud", {}).get("enabled")),
                    "cloud_devices": sorted(self.poller.cloud_devices.keys()),
                    "cloud_error": self.poller._cloud_error,
                    "cloud_connected": bool(self.poller.cloud and self.poller.cloud.client and self.poller.cloud.client.connected),
                    "cloud_device_list": [
                        {key: device.get(key) for key in ("snNumber", "deviceId", "productKey", "productModel", "productId", "name")}
                        for device in (self.poller.cloud.device_list if self.poller.cloud else [])
                    ],
                },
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


def create_server(config, poller, storage):
    Handler.config = config
    Handler.poller = poller
    Handler.storage = storage
    host = config["server"]["host"]
    port = int(config["server"]["port"])
    return ThreadingHTTPServer((host, port), Handler)
