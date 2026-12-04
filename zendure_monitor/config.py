import json
from pathlib import Path

DEFAULT_CONFIG = {
    "server": {"host": "0.0.0.0", "port": 8080},
    "poll_interval_seconds": 5,
    "history_days": 30,
    "database": "zendure.db",
    "demo_mode": False,
    "devices": {
        "p1": {
            "enabled": True,
            "base_url": "http://192.168.1.50",
            "report_path": "/properties/report",
            "timeout_seconds": 5,
            "fields": {
                "v_l1": "voltageL1",
                "v_l2": "voltageL2",
                "v_l3": "voltageL3",
                "p_l1": "powerL1",
                "p_l2": "powerL2",
                "p_l3": "powerL3",
                "p_total": "totalPower",
                "freq": "frequency",
            },
        },
        "battery": {
            "enabled": True,
            "base_url": "http://192.168.1.51",
            "report_path": "/properties/report",
            "timeout_seconds": 5,
            "fields": {
                "soc": "soc",
                "batt_power": "electricalPower",
                "solar_power": "solarPower",
                "grid_power": "gridPower",
            },
        },
    },
}


def _merge(base, override):
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(path="config.json"):
    config_path = Path(path)
    if not config_path.exists():
        config_path = Path("config.example.json")
    with open(config_path, encoding="utf-8") as handle:
        data = json.load(handle)
    return _merge(DEFAULT_CONFIG, data)
