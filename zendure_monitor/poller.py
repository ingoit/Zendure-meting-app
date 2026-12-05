import threading
import time

from .client import Simulator, ZendureDevice, fetch_json


class Poller:
    def __init__(self, config, storage):
        self.config = config
        self.storage = storage
        self.interval = max(1, int(config.get("poll_interval_seconds", 5)))
        self.history_days = int(config.get("history_days", 30))
        self.status = {}
        self.last_measurement = None
        self.raw = {}
        self._stop = threading.Event()
        self._thread = None
        self.simulator = Simulator() if config.get("demo_mode") else None
        self.devices = {}
        for name, settings in config.get("devices", {}).items():
            if not settings.get("enabled", True):
                continue
            self.devices[name] = ZendureDevice(name, settings)
            self.status[name] = {"online": False, "last_ok": None, "last_error": None}

    def poll_once(self):
        ts = int(time.time())
        if self.simulator is not None:
            self.simulator.begin_cycle()
        row = {"ts": ts}
        for name, device in self.devices.items():
            try:
                if self.simulator is not None:
                    reading = self.simulator.poll(name)
                else:
                    reading = device.poll()
                    self.raw[name] = device.last_payload
                row.update(reading)
                self.status[name] = {"online": True, "last_ok": ts, "last_error": None}
            except Exception as exc:
                previous = self.status[name]
                self.status[name] = {
                    "online": False,
                    "last_ok": previous["last_ok"],
                    "last_error": str(exc),
                }
        self.storage.insert(row)
        self.storage.cleanup(self.history_days * 86400)
        self.last_measurement = row
        return row

    def fetch_raw(self, name, path):
        device = self.devices.get(name)
        if device is None:
            raise KeyError(f"onbekend apparaat: {name}")
        return fetch_json(device.base_url + path, device.timeout)

    def _loop(self):
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception:
                pass
            self._stop.wait(self.interval)

    def start(self):
        self.poll_once()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
