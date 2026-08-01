"""Message bus — the 'intermediate' that connects every process.

Three implementations, one interface:

* InMemoryBus  — synchronous, dependency-free. Tests + single-process runs.
* TcpHub       — a tiny stdlib TCP broker. Run it once (`python -m rehax.hub`);
                 every other process connects to it.
* TcpBus       — a stdlib TCP client speaking to the hub. Used by capture
                 servers, the fusion service, and any subscriber.

Deliberately NO third-party dependency (no pyzmq): the multi-process setup runs
on a stock Python install. TcpBus reconnects automatically, so you can start the
hub, sensors, fusion, and UI in ANY order and restart any of them at will.

Wire protocol: newline-delimited JSON over TCP.
  client -> hub : {"op":"sub","prefix":"raw."}
                  {"op":"pub","topic":"raw.kinect-01","data":{...}}
  hub -> client : {"topic":"raw.kinect-01","data":{...}}   (a delivered message)

Topic convention:
  raw.<source_id>   one per sensor      subscribe "raw." to get every sensor
  fused             the fusion output   subscribe "fused"
"""
from __future__ import annotations

import abc
import json
import socket
import threading
import time
from dataclasses import dataclass, field
from typing import Callable

Handler = Callable[[str, dict], None]

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 5570


class Subscription(abc.ABC):
    @abc.abstractmethod
    def cancel(self) -> None: ...


class MessageBus(abc.ABC):
    @abc.abstractmethod
    def publish(self, topic: str, message: dict) -> None: ...

    @abc.abstractmethod
    def subscribe(self, topic_prefix: str, handler: Handler) -> Subscription: ...

    def close(self) -> None:
        pass

    def __enter__(self) -> "MessageBus":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# --------------------------------------------------------------------------- #
# In-memory (tests + single process)
# --------------------------------------------------------------------------- #
@dataclass
class _MemSub(Subscription):
    bus: "InMemoryBus"
    prefix: str
    handler: Handler

    def cancel(self) -> None:
        self.bus._remove(self)


class InMemoryBus(MessageBus):
    """Delivers synchronously on the publishing thread."""

    def __init__(self) -> None:
        self._subs: list[_MemSub] = []
        self._lock = threading.Lock()

    def publish(self, topic: str, message: dict) -> None:
        with self._lock:
            targets = [s for s in self._subs if topic.startswith(s.prefix)]
        for sub in targets:
            sub.handler(topic, message)

    def subscribe(self, topic_prefix: str, handler: Handler) -> Subscription:
        sub = _MemSub(self, topic_prefix, handler)
        with self._lock:
            self._subs.append(sub)
        return sub

    def _remove(self, sub: _MemSub) -> None:
        with self._lock:
            if sub in self._subs:
                self._subs.remove(sub)


# --------------------------------------------------------------------------- #
# TCP hub (broker)
# --------------------------------------------------------------------------- #
@dataclass(eq=False)  # identity hash so instances can live in a set
class _Client:
    sock: socket.socket
    prefixes: set[str] = field(default_factory=set)
    send_lock: threading.Lock = field(default_factory=threading.Lock)

    def send(self, line: bytes) -> bool:
        with self.send_lock:
            try:
                self.sock.sendall(line)
                return True
            except OSError:
                return False


class TcpHub:
    """Stdlib TCP publish/subscribe broker. Forwards each published message to
    every OTHER client subscribed to a matching topic prefix."""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.host = host
        self.port = port
        self._clients: set[_Client] = set()
        self._lock = threading.Lock()
        self._srv: socket.socket | None = None
        self._running = False

    def serve_forever(self) -> None:
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind((self.host, self.port))
        self._srv.listen(64)
        self._running = True
        print(f"[hub] listening on {self.host}:{self.port}")
        try:
            while self._running:
                conn, _addr = self._srv.accept()
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                threading.Thread(target=self._serve_client, args=(conn,),
                                 daemon=True).start()
        except OSError:
            pass
        finally:
            self._srv.close()

    def _serve_client(self, conn: socket.socket) -> None:
        client = _Client(sock=conn)
        with self._lock:
            self._clients.add(client)
        reader = conn.makefile("rb")
        try:
            for raw in reader:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    msg = json.loads(raw)
                except ValueError:
                    continue
                op = msg.get("op")
                if op == "sub":
                    client.prefixes.add(msg.get("prefix", ""))
                elif op == "pub":
                    self._forward(msg.get("topic", ""), msg.get("data", {}), client)
        except OSError:
            pass
        finally:
            with self._lock:
                self._clients.discard(client)
            try:
                conn.close()
            except OSError:
                pass

    def _forward(self, topic: str, data: dict, sender: _Client) -> None:
        line = (json.dumps({"topic": topic, "data": data}) + "\n").encode("utf-8")
        with self._lock:
            targets = [
                c for c in self._clients
                if c is not sender and any(topic.startswith(p) for p in c.prefixes)
            ]
        dead = [c for c in targets if not c.send(line)]
        if dead:
            with self._lock:
                for c in dead:
                    self._clients.discard(c)

    def stop(self) -> None:
        self._running = False
        if self._srv:
            self._srv.close()


def run_hub(host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
    """Run the broker forever (blocks). Entry point for `python -m rehax.hub`."""
    TcpHub(host, port).serve_forever()


# --------------------------------------------------------------------------- #
# TCP client bus (per process)
# --------------------------------------------------------------------------- #
class _TcpSub(Subscription):
    def __init__(self, bus: "TcpBus", prefix: str, handler: Handler) -> None:
        self._bus = bus
        self.prefix = prefix
        self.handler = handler

    def cancel(self) -> None:
        self._bus._remove(self)


class TcpBus(MessageBus):
    """Connects to a TcpHub. Auto-reconnects and re-subscribes, so process
    start order does not matter and the hub can be restarted underneath it."""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
        self.host = host
        self.port = port
        self._sock: socket.socket | None = None
        self._send_lock = threading.Lock()
        self._subs: list[_TcpSub] = []
        self._subs_lock = threading.Lock()
        self._running = True
        self._connected = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    # -- connection management ------------------------------------------
    def _run(self) -> None:
        while self._running:
            try:
                sock = socket.create_connection((self.host, self.port), timeout=5)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self._sock = sock
                self._resubscribe()
                self._connected.set()
                self._read_loop(sock)
            except OSError:
                pass
            self._connected.clear()
            self._sock = None
            if self._running:
                time.sleep(1.0)  # hub down / not up yet -> retry

    def _read_loop(self, sock: socket.socket) -> None:
        reader = sock.makefile("rb")
        for raw in reader:
            if not self._running:
                break
            raw = raw.strip()
            if not raw:
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            topic, data = msg.get("topic", ""), msg.get("data", {})
            with self._subs_lock:
                handlers = [s.handler for s in self._subs if topic.startswith(s.prefix)]
            for h in handlers:
                try:
                    h(topic, data)
                except Exception:
                    pass  # a bad handler must not kill the read loop

    def _resubscribe(self) -> None:
        with self._subs_lock:
            prefixes = {s.prefix for s in self._subs}
        for p in prefixes:
            self._send({"op": "sub", "prefix": p})

    def _send(self, obj: dict) -> None:
        sock = self._sock
        if sock is None:
            return  # not connected yet; streaming data is fine to drop briefly
        line = (json.dumps(obj) + "\n").encode("utf-8")
        with self._send_lock:
            try:
                sock.sendall(line)
            except OSError:
                pass

    # -- MessageBus API -------------------------------------------------
    def publish(self, topic: str, message: dict) -> None:
        self._send({"op": "pub", "topic": topic, "data": message})

    def subscribe(self, topic_prefix: str, handler: Handler) -> Subscription:
        sub = _TcpSub(self, topic_prefix, handler)
        with self._subs_lock:
            self._subs.append(sub)
        self._send({"op": "sub", "prefix": topic_prefix})
        return sub

    def _remove(self, sub: _TcpSub) -> None:
        with self._subs_lock:
            if sub in self._subs:
                self._subs.remove(sub)

    def wait_connected(self, timeout: float = 5.0) -> bool:
        return self._connected.wait(timeout)

    def close(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass


if __name__ == "__main__":
    run_hub()
