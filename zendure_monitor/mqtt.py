import socket
import struct
import threading
import time


def _encode_string(value):
    data = value.encode("utf-8")
    return struct.pack(">H", len(data)) + data


def _encode_remaining_length(length):
    out = bytearray()
    while True:
        digit = length % 128
        length //= 128
        if length > 0:
            digit |= 0x80
        out.append(digit)
        if length == 0:
            return bytes(out)


class MqttClient:
    def __init__(self, host, port, username=None, password=None, client_id="zendure-monitor", keepalive=60):
        self.host = host
        self.port = int(port)
        self.username = username
        self.password = password
        self.client_id = client_id
        self.keepalive = keepalive
        self.on_message = None
        self.connected = False
        self.sock = None
        self._send_lock = threading.Lock()
        self._packet_id = 0
        self._stop = threading.Event()
        self._thread = None

    def _next_packet_id(self):
        self._packet_id = (self._packet_id % 0xFFFF) + 1
        return self._packet_id

    def _send(self, first_byte, body):
        packet = bytes([first_byte]) + _encode_remaining_length(len(body)) + body
        with self._send_lock:
            self.sock.sendall(packet)

    def _read_exact(self, count):
        chunks = bytearray()
        while len(chunks) < count:
            chunk = self.sock.recv(count - len(chunks))
            if not chunk:
                raise ConnectionError("verbinding gesloten door broker")
            chunks.extend(chunk)
        return bytes(chunks)

    def _read_remaining_length(self):
        multiplier = 1
        value = 0
        while True:
            digit = self._read_exact(1)[0]
            value += (digit & 0x7F) * multiplier
            if not digit & 0x80:
                return value
            multiplier *= 128

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=10)
        self.sock.settimeout(1.0)
        flags = 0x02
        payload = _encode_string(self.client_id)
        if self.username is not None:
            flags |= 0xC0
            payload += _encode_string(self.username)
            if self.password is not None:
                payload += _encode_string(self.password)
        variable = b"\x00\x06MQIsdp" + bytes([3, flags]) + struct.pack(">H", self.keepalive)
        self._send(0x10, variable + payload)
        header = self._read_exact(1)[0]
        remaining = self._read_remaining_length()
        body = self._read_exact(remaining) if remaining else b""
        if header >> 4 != 2 or len(body) < 2 or body[1] != 0:
            raise ConnectionError("MQTT connect geweigerd door broker")
        self.connected = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def subscribe(self, topic):
        packet_id = self._next_packet_id()
        body = struct.pack(">H", packet_id) + _encode_string(topic) + b"\x00"
        self._send(0x82, body)

    def publish(self, topic, payload):
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        self._send(0x30, _encode_string(topic) + payload)

    def ping(self):
        self._send(0xC0, b"")

    def _loop(self):
        last_ping = time.time()
        while not self._stop.is_set():
            try:
                header = self._read_exact(1)[0]
                remaining = self._read_remaining_length()
                body = self._read_exact(remaining) if remaining else b""
            except socket.timeout:
                if time.time() - last_ping > self.keepalive / 2:
                    try:
                        self.ping()
                        last_ping = time.time()
                    except OSError:
                        break
                continue
            except OSError:
                break
            packet_type = header >> 4
            if packet_type == 3 and self.on_message is not None:
                topic_len = struct.unpack(">H", body[:2])[0]
                topic = body[2:2 + topic_len].decode("utf-8")
                qos = (header >> 1) & 0x03
                offset = 2 + topic_len
                if qos > 0:
                    packet_id = struct.unpack(">H", body[offset:offset + 2])[0]
                    offset += 2
                    self._send(0x40, struct.pack(">H", packet_id))
                self.on_message(topic, body[offset:])
            elif packet_type == 13:
                last_ping = time.time()
        self.connected = False

    def close(self):
        self._stop.set()
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
