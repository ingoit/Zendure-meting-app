import os
import threading
import time

from .client import Simulator, ZendureDevice, fetch_json
from .cloud import ZendureCloud, device_id
from .dsmr import DsmrReader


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
        self.cloud_devices = {}
        self.dsmr_devices = {}
        self.cloud_cfg = config.get("cloud", {})
        self.cloud = None
        self._cloud_error = None
        for name, settings in config.get("devices", {}).items():
            if not settings.get("enabled", True):
                continue
            if settings.get("source", "local") == "cloud":
                self.cloud_devices[name] = settings
                self.status[name] = {"online": False, "last_ok": None, "last_error": "cloud nog niet verbonden"}
            elif settings.get("source", "local") == "dsmr":
                reader = DsmrReader(
                    settings.get("port", "/dev/ttyUSB0"),
                    int(settings.get("baudrate", 115200)),
                    settings.get("fields", {}),
                )
                reader.start()
                self.dsmr_devices[name] = reader
                self.status[name] = {"online": False, "last_ok": None, "last_error": "nog geen telegrammen ontvangen"}
            else:
                self.devices[name] = ZendureDevice(name, settings)
                self.status[name] = {"online": False, "last_ok": None, "last_error": None}

    def _ensure_cloud(self):
        if not self.cloud_devices or not self.cloud_cfg.get("enabled"):
            return
        if self.cloud is not None and self.cloud.client is not None and self.cloud.client.connected:
            return
        token_env = self.cloud_cfg.get("token_env", "ZENDURE_CLOUD_TOKEN")
        token = os.environ.get(token_env)
        if not token:
            self._cloud_error = f"omgevingsvariabele {token_env} is niet gezet"
            return
        try:
            cloud = ZendureCloud(token)
            cloud.fetch_device_list()
            cloud.connect()
            self.cloud = cloud
            self._cloud_error = None
            for name, settings in self.cloud_devices.items():
                device = cloud.resolve(settings)
                if device is None:
                    self.cloud_devices[name] = None
                    self.status[name] = {"online": False, "last_ok": self.status[name]["last_ok"], "last_error": "apparaat niet gevonden in cloud deviceList"}
                else:
                    self.cloud_devices[name] = device
        except Exception as exc:
            self._cloud_error = str(exc)
            self.cloud = None

    def poll_once(self):
        ts = int(time.time())
        if self.simulator is not None:
            self.simulator.begin_cycle()
        self._ensure_cloud()
        row = {"ts": ts}
        if self.cloud is not None:
            for name, device in list(self.cloud_devices.items()):
                if not isinstance(device, dict) or not device_id(device):
                    continue
                try:
                    self.cloud.request(device)
                except Exception as exc:
                    previous = self.status[name]
                    self.status[name] = {"online": False, "last_ok": previous["last_ok"], "last_error": str(exc)}
            time.sleep(min(2.0, self.interval / 2))
            for name, device in list(self.cloud_devices.items()):
                if not isinstance(device, dict) or not device_id(device):
                    continue
                try:
                    settings = self.config["devices"][name]
                    reading = self.cloud.reading(device, settings.get("fields", {}))
                    row.update(reading)
                    self.raw[name] = self.cloud.latest.get(device_id(device))
                    if self.cloud.is_fresh(device, max(30, self.interval * 3)):
                        self.status[name] = {"online": True, "last_ok": ts, "last_error": None}
                    else:
                        previous = self.status[name]
                        self.status[name] = {"online": False, "last_ok": previous["last_ok"], "last_error": "nog geen data ontvangen via MQTT"}
                except Exception as exc:
                    previous = self.status[name]
                    self.status[name] = {"online": False, "last_ok": previous["last_ok"], "last_error": str(exc)}
        for name, reader in self.dsmr_devices.items():
            if reader.is_fresh(max(30, self.interval * 3)):
                row.update(reader.latest)
                self.raw[name] = reader.last_telegram
                self.status[name] = {"online": True, "last_ok": ts, "last_error": None}
            else:
                previous = self.status[name]
                self.status[name] = {"online": False, "last_ok": previous["last_ok"], "last_error": "geen telegrammen van de P1-poort"}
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
        if self._cloud_error:
            for name in self.cloud_devices:
                if name not in self.raw or self.status[name]["online"] is False:
                    previous = self.status[name]
                    self.status[name] = {"online": False, "last_ok": previous["last_ok"], "last_error": self._cloud_error}
        self.storage.insert(row)
        self.storage.cleanup(self.history_days * 86400)
        self.last_measurement = row
        return row

    def fetch_raw(self, name, path):
        if name in self.cloud_devices and self.cloud is not None:
            device = self.cloud_devices[name]
            if isinstance(device, dict) and device_id(device):
                payload = self.cloud.latest.get(device_id(device))
                if payload is None:
                    raise RuntimeError("nog geen cloud-data ontvangen")
                return payload
        if name in self.dsmr_devices:
            telegram = self.dsmr_devices[name].last_telegram
            if telegram is None:
                raise RuntimeError("nog geen telegrammen ontvangen")
            return {"telegram": telegram}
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
        if self.cloud is not None:
            self.cloud.close()
        for reader in self.dsmr_devices.values():
            reader.stop()
        if self._thread is not None:
            self._thread.join(timeout=5)
