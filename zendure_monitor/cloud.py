import base64
import hashlib
import json
import secrets
import time
import urllib.request

from .client import extract
from .mqtt import MqttClient

HA_KEY = "C*dafwArEOXK"


def device_id(device):
    return device.get("deviceKey") or device.get("deviceId") or device.get("snNumber") or device.get("sn") or ""


def prod_key(device):
    return device.get("productKey") or device.get("prodkey") or ""


class ZendureCloud:
    def __init__(self, token, timeout=10):
        decoded = base64.b64decode(token.strip()).decode("utf-8")
        self.api_url, self.app_key = decoded.rsplit(".", 1)
        self.timeout = timeout
        self.device_list = []
        self.mqtt_info = {}
        self.latest = {}
        self.latest_ts = {}
        self.client = None

    def _headers(self, body):
        timestamp = int(time.time())
        nonce = str(secrets.randbelow(90000) + 10000)
        params = {**body, "timestamp": timestamp, "nonce": nonce}
        body_str = "".join(f"{key}{value}" for key, value in sorted(params.items()))
        sign = hashlib.sha1(f"{HA_KEY}{body_str}{HA_KEY}".encode("utf-8")).hexdigest().upper()
        return {
            "Content-Type": "application/json",
            "timestamp": str(timestamp),
            "nonce": nonce,
            "clientid": "zenHa",
            "sign": sign,
        }

    def fetch_device_list(self):
        body = {"appKey": self.app_key}
        request = urllib.request.Request(
            self.api_url + "/api/ha/deviceList",
            data=json.dumps(body).encode("utf-8"),
            headers=self._headers(body),
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        if data.get("code") != 200 or not data.get("success"):
            raise RuntimeError(f"Zendure cloud geweigerd: {data.get('msg') or data.get('code')}")
        result = data.get("data") or {}
        self.device_list = result.get("deviceList", [])
        self.mqtt_info = result.get("mqtt", {})
        return result

    def _on_message(self, topic, payload):
        parts = topic.split("/")
        if len(parts) >= 4 and parts[0] == "iot":
            device_id = parts[2]
            try:
                self.latest[device_id] = json.loads(payload.decode("utf-8"))
                self.latest_ts[device_id] = time.time()
            except (ValueError, UnicodeDecodeError):
                pass

    def connect(self):
        url = self.mqtt_info.get("url", "")
        host, port = url.rsplit(":", 1) if ":" in url else (url, "1883")
        self.client = MqttClient(
            host,
            port,
            username=self.mqtt_info.get("username"),
            password=self.mqtt_info.get("password"),
            client_id=self.mqtt_info.get("clientId", "zendure-monitor"),
        )
        self.client.on_message = self._on_message
        self.client.connect()
        for device in self.device_list:
            self.client.subscribe(f"iot/{prod_key(device)}/{device_id(device)}/#")

    def resolve(self, settings):
        sn = settings.get("sn")
        product = settings.get("product")
        if sn:
            for device in self.device_list:
                if sn in (device.get("snNumber", ""), device.get("deviceKey", ""), device.get("deviceId", ""), device.get("sn", "")):
                    return device
            return None
        if product:
            needle = str(product).lower()
            for device in self.device_list:
                haystack = f"{device.get('productKey', '')} {device.get('productModel', '')} {device.get('productId', '')} {device.get('name', '')}".lower()
                if needle in haystack:
                    return device
            return None
        if len(self.device_list) == 1:
            return self.device_list[0]
        return None

    def request(self, device):
        self.client.publish(
            f"iot/{prod_key(device)}/{device_id(device)}/properties/read",
            json.dumps({"properties": ["getAll"]}),
        )

    def reading(self, device, fields):
        payload = self.latest.get(device_id(device), {})
        return {field: extract(payload, spec) for field, spec in fields.items()}

    def is_fresh(self, device, max_age):
        ts = self.latest_ts.get(device_id(device))
        return ts is not None and (time.time() - ts) <= max_age

    def close(self):
        if self.client is not None:
            self.client.close()
