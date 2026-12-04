import sys

from zendure_monitor.config import load_config
from zendure_monitor.poller import Poller
from zendure_monitor.server import create_server
from zendure_monitor.storage import Storage


def main():
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.json"
    config = load_config(config_path)
    storage = Storage(config["database"])
    poller = Poller(config, storage)
    poller.start()
    server = create_server(config, poller, storage)
    host = config["server"]["host"]
    port = int(config["server"]["port"])
    print(f"Zendure monitoring draait op http://{host}:{port} (demo_mode={config.get('demo_mode')})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        poller.stop()
        server.server_close()


if __name__ == "__main__":
    main()
