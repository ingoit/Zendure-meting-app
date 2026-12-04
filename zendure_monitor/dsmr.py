import os
import re
import termios
import threading
import time

BAUDRATES = {
    9600: termios.B9600,
    115200: termios.B115200,
}

TELEGRAM_RE = re.compile(rb"/[^!]*![0-9A-Fa-f]{4}", re.DOTALL)
OBIS_RE = re.compile(r"^([0-9-]+:[0-9.]+)\(([0-9.]+)")


def parse_telegram(data):
    values = {}
    for line in data.decode("utf-8", errors="replace").splitlines():
        match = OBIS_RE.match(line.strip())
        if match:
            values[match.group(1)] = float(match.group(2))
    return values


def open_serial(path, baudrate):
    fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    attrs = termios.tcgetattr(fd)
    attrs[0] = 0
    attrs[1] = 0
    attrs[3] = 0
    baud = BAUDRATES.get(baudrate, termios.B115200)
    attrs[4] = baud
    attrs[5] = baud
    attrs[6][termios.VMIN] = 0
    attrs[6][termios.VTIME] = 1
    termios.tcsetattr(fd, termios.TCSANOW, attrs)
    return fd


class DsmrReader:
    def __init__(self, path, baudrate=115200, fields=None):
        self.path = path
        self.baudrate = baudrate
        self.fields = fields or {}
        self.latest = {}
        self.last_telegram = None
        self.last_ts = None
        self._buffer = b""
        self._fd = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._stop.is_set():
            try:
                if self._fd is None:
                    self._fd = open_serial(self.path, self.baudrate)
                data = os.read(self._fd, 8192)
                if not data:
                    time.sleep(0.5)
                    continue
                self._buffer += data
                end = 0
                for match in TELEGRAM_RE.finditer(self._buffer):
                    telegram = match.group(0)
                    values = parse_telegram(telegram)
                    reading = {}
                    for field, obis in self.fields.items():
                        if obis in values:
                            reading[field] = values[obis]
                    if reading:
                        self.latest = reading
                        self.last_telegram = telegram.decode("utf-8", errors="replace")
                        self.last_ts = time.time()
                    end = match.end()
                self._buffer = self._buffer[end:] if end else self._buffer[-8192:]
            except OSError:
                if self._fd is not None:
                    try:
                        os.close(self._fd)
                    except OSError:
                        pass
                    self._fd = None
                time.sleep(2)

    def is_fresh(self, max_age=30):
        return self.last_ts is not None and (time.time() - self.last_ts) <= max_age

    def stop(self):
        self._stop.set()
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
