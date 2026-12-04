import json
from pathlib import Path

DEFAULT_CONFIG = {
    "server": {"host": "0.0.0.0", "port": 8080},
    "poll_interval_seconds": 5,
    "history_days": 30,
    "database": "zendure.db",
    "demo_mode": False,
    "cloud": {"enabled": False, "token_env": "ZENDURE_CLOUD_TOKEN"},
    "devices": {
        "p1": {
            "enabled": True,
            "source": "local",
            "base_url": "http://192.168.1.50",
            "report_path": "/properties/report",
            "timeout_seconds": 5,
            "fields": {
                "p_l1": "a_aprt_power",
                "p_l2": "b_aprt_power",
                "p_l3": "c_aprt_power",
                "p_total": "total_power",
            },
        },
        "meter": {
            "enabled": True,
            "source": "dsmr",
            "port": "/dev/ttyUSB0",
            "baudrate": 115200,
            "fields": {
                "v_l1": "1-0:32.7.0",
                "v_l2": "1-0:52.7.0",
                "v_l3": "1-0:72.7.0",
                "freq": "1-0:14.7.0",
            },
        },
        "battery": {
            "enabled": True,
            "source": "local",
            "base_url": "http://192.168.1.51",
            "report_path": "/properties/report",
            "timeout_seconds": 5,
            "fields": {
                "soc": "properties.electricLevel",
                "batt_power": ["properties.packInputPower", "-properties.outputPackPower"],
                "solar_power": "properties.solarInputPower",
                "grid_power": "properties.gridInputPower",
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
