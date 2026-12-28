"""Background process: keeps the model in memory and answers bash over localhost.

Bash can open TCP connections with no external program (/dev/tcp), so a prediction
costs no process launch. The port and a random token live in a file only you can read;
requests without the token are ignored.

Request:  token, verb, args..., each ending in a NUL byte.  Reply: one string + NUL.
"""
import fcntl
import hmac
import os
import secrets
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time

from .model import NOT_RUN, START
from .store import Store, home

NARGS = {"predict": 3, "log": 5, "reload": 0, "ping": 0, "stop": 0}


class Engine:
    def __init__(self, store: Store):
        self.store = store
        self.lock = threading.Lock()
        self.prev = {}  # session -> last command
        self.reload()

    def reload(self):
        self.model = self.store.build_model()
        return "ok"

    def predict(self, session, cwd, prefix):
        best = self.model.predict(prefix, self.prev.get(session, START), cwd)
        return best[0][0] if best else ""

    def log(self, session, cwd, exit_code, duration_ms, command):
        command = command.rstrip()
        code = int(exit_code)
        if self.store.add(command, session, cwd, code, int(duration_ms), time.time()):
            self.model.learn(command, self.prev.get(session, START), cwd, code)
            if code not in NOT_RUN:
                self.prev[session] = command
        return "ok"

    def ping(self):
        return str(os.getpid())


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(1)
        buf, need = b"", 2
        try:
            while True:
                parts = buf.split(b"\0")
                if len(parts) > 1 and not hmac.compare_digest(parts[0], self.server.token):
                    return
                if len(parts) > 2:
                    verb = parts[1].decode("utf-8", "replace")
                    if verb not in NARGS:
                        return
                    need = 2 + NARGS[verb]
                    if len(parts) > need:
                        break
                chunk = self.request.recv(65536)
                if not chunk or len(buf) > 1 << 20:
                    return
                buf += chunk
            args = [p.decode("utf-8", "replace") for p in parts[2:need]]
            if verb == "stop":
                self.request.sendall(b"ok\0")
                threading.Thread(target=self.server.shutdown).start()
                return
            engine = self.server.engine
            with engine.lock:
                reply = getattr(engine, verb)(*args)
            self.request.sendall(reply.encode("utf-8", "replace") + b"\0")
        except (OSError, ValueError):
            pass  # the shell gave up waiting, or sent junk


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    request_queue_size = 64


def run():
    lock = open(home() / "daemon.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0  # another daemon is already running
    engine = Engine(Store())
    with Server(("127.0.0.1", 0), Handler) as server:
        server.engine = engine
        token = secrets.token_hex(16)
        server.token = token.encode()
        addr, tmp = home() / "daemon.addr", home() / "daemon.addr.tmp"
        tmp.unlink(missing_ok=True)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(f"{server.server_address[1]} {token}\n")
        os.replace(tmp, addr)
        signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=server.shutdown).start())
        try:
            server.serve_forever()
        finally:
            addr.unlink(missing_ok=True)
    return 0


def ask(verb, *args, timeout=2.0):
    """Send one request from Python. Returns None if the daemon isn't running."""
    try:
        port, token = (home() / "daemon.addr").read_text().split()
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout) as s:
            s.sendall(b"".join(a.encode() + b"\0" for a in (token, verb, *args)))
            data = b""
            while not data.endswith(b"\0"):
                chunk = s.recv(65536)
                if not chunk:
                    return None
                data += chunk
            return data[:-1].decode()
    except (OSError, ValueError):
        return None


def start(wait=5.0):
    if ask("ping"):
        return True
    subprocess.Popen(
        [sys.executable, "-m", "ghostline", "daemon"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=open(home() / "daemon.log", "a"), start_new_session=True, cwd="/",
    )
    end = time.time() + wait
    while time.time() < end:
        if ask("ping"):
            return True
        time.sleep(0.03)
    return False


def stop():
    if ask("stop") is None:
        return False
    for _ in range(100):
        if not (home() / "daemon.addr").exists():
            break
        time.sleep(0.02)
    return True
