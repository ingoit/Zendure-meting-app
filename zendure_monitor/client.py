import json
import math
import random
import time
import urllib.request


def dig(data, path):
    current = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def extract(payload, spec):
    if isinstance(spec, list):
        total = 0.0
        found = False
        for item in spec:
            sign = 1.0
            path = item
            if item.startswith("-"):
                sign = -1.0
                path = item[1:]
            value = dig(payload, path)
            if isinstance(value, (int, float)):
                total += sign * float(value)
                found = True
        return total if found else None
    value = dig(payload, spec)
    return float(value) if isinstance(value, (int, float)) else None


def fetch_json(url, timeout):
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url, payload, timeout):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        body = response.read().decode("utf-8")
    try:
        return json.loads(body)
    except ValueError:
        return {"raw": body}


class ZendureDevice:
    def __init__(self, name, settings):
        self.name = name
        self.base_url = settings["base_url"].rstrip("/")
        self.report_path = settings.get("report_path", "/properties/report")
        self.timeout = settings.get("timeout_seconds", 5)
        self.fields = settings.get("fields", {})
        self.last_payload = None

    def poll(self):
        payload = fetch_json(self.base_url + self.report_path, self.timeout)
        self.last_payload = payload
        reading = {}
        for field, spec in self.fields.items():
            reading[field] = extract(payload, spec)
        return reading


class Simulator:
    def __init__(self, capacity_wh=1920.0):
        self.soc = 55.0
        self.capacity_wh = capacity_wh
        self.last_ts = None
        self.current = {}

    def begin_cycle(self):
        now = time.time()
        lt = time.localtime(now)
        hour = lt.tm_hour + lt.tm_min / 60.0 + lt.tm_sec / 3600.0
        if 6.0 <= hour <= 21.0:
            solar = 900.0 * math.sin(math.pi * (hour - 6.0) / 15.0)
        else:
            solar = 0.0
        solar = max(0.0, solar * random.uniform(0.85, 1.05))
        home = 260.0 + 140.0 * math.sin((hour - 9.0) / 24.0 * 2.0 * math.pi) + random.uniform(-40.0, 40.0)
        home = max(80.0, home)
        dt = 5.0 if self.last_ts is None else max(1.0, now - self.last_ts)
        self.last_ts = now
        if solar >= home:
            charge = min(solar - home, 400.0)
            if self.soc >= 99.5:
                charge = 0.0
            discharge = 0.0
            grid = home - solar + charge
        else:
            discharge = min(home - solar, 800.0)
            if self.soc <= 5.0:
                discharge = 0.0
            charge = 0.0
            grid = (home - solar) - discharge
        batt_power = charge - discharge
        self.soc = min(100.0, max(0.0, self.soc + batt_power * dt / 3600.0 / self.capacity_wh * 100.0))
        base_v = 230.0 + 2.0 * math.sin(now / 600.0)
        self.current = {
            "solar": solar,
            "home": home,
            "grid": grid,
            "batt_power": batt_power,
            "soc": self.soc,
            "voltages": [base_v + random.uniform(-1.5, 1.5) for _ in range(3)],
            "freq": 50.0 + random.uniform(-0.05, 0.05),
        }

    def poll(self, name):
        current = self.current
        if name == "p1":
            per_phase = current["grid"] / 3.0
            return {
                "v_l1": current["voltages"][0],
                "v_l2": current["voltages"][1],
                "v_l3": current["voltages"][2],
                "p_l1": per_phase + random.uniform(-15.0, 15.0),
                "p_l2": per_phase + random.uniform(-15.0, 15.0),
                "p_l3": per_phase + random.uniform(-15.0, 15.0),
                "p_total": current["grid"],
                "freq": current["freq"],
            }
        return {
            "soc": current["soc"],
            "batt_power": current["batt_power"],
            "solar_power": current["solar"],
            "grid_power": current["grid"],
        }
