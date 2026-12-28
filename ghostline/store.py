"""SQLite storage. One row per command run; the model is rebuilt from it at startup."""
import os
import re
import sqlite3
from pathlib import Path

from .filters import should_store
from .model import NOT_RUN, START, Model

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY,
    ts          REAL,              -- unix time; NULL if the old history had none
    session     TEXT NOT NULL,     -- one per terminal window
    cwd         TEXT,              -- folder the command was run from
    command     TEXT NOT NULL,
    exit_code   INTEGER,
    duration_ms INTEGER,
    source      TEXT NOT NULL      -- 'live' or the history file it came from
);
CREATE INDEX IF NOT EXISTS events_command ON events(command);
"""


def home() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    path = Path(os.environ.get("GHOSTLINE_HOME") or os.path.join(base, "ghostline"))
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


class Store:
    def __init__(self, path=None):
        path = path or home() / "history.db"
        self.db = sqlite3.connect(str(path), check_same_thread=False, timeout=5)
        os.chmod(path, 0o600)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.execute("PRAGMA secure_delete=ON")  # `forget` really erases
        self.db.executescript(SCHEMA)

    def add(self, command, session, cwd=None, exit_code=None, duration_ms=None, ts=None, source="live"):
        if not should_store(command):
            return False
        with self.db:
            self.db.execute(
                "INSERT INTO events (ts, session, cwd, command, exit_code, duration_ms, source)"
                " VALUES (?,?,?,?,?,?,?)",
                (ts, session, cwd, command, exit_code, duration_ms, source),
            )
        return True

    def import_file(self, path: Path):
        """Import a bash or zsh history file once. Returns (added, skipped) or None if already done."""
        source = str(path)
        if self.db.execute("SELECT 1 FROM events WHERE source=? LIMIT 1", (source,)).fetchone():
            return None
        rows, skipped = [], 0
        for ts, cmd in read_history(path):
            if should_store(cmd):
                rows.append((ts, source, cmd, source))
            else:
                skipped += 1
        with self.db:
            self.db.executemany("INSERT INTO events (ts, session, command, source) VALUES (?,?,?,?)", rows)
        return len(rows), skipped

    def forget(self, command):
        with self.db:
            n = self.db.execute("DELETE FROM events WHERE command=?", (command,)).rowcount
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return n

    def events(self):
        """Yield (command, prev, cwd, exit_code): imported history first, then live, each in order."""
        last = {}
        for session, cwd, command, code in self.db.execute(
            "SELECT session, cwd, command, exit_code FROM events ORDER BY source='live', id"
        ):
            yield command, last.get(session, START), cwd, code
            if code not in NOT_RUN:
                last[session] = command

    def build_model(self) -> Model:
        model = Model()
        for command, prev, cwd, code in self.events():
            model.learn(command, prev, cwd, code)
        return model


def _unmetafy(raw: bytes) -> bytes:
    """zsh escapes some bytes on disk as 0x83 followed by the byte XOR 32."""
    out, it = bytearray(), iter(raw)
    for b in it:
        out.append(next(it, 0) ^ 32 if b == 0x83 else b)
    return bytes(out)


def read_history(path: Path):
    """Yield (timestamp or None, command) from a bash or zsh history file."""
    raw = Path(path).read_bytes()
    is_zsh = "zsh" in Path(path).name
    if is_zsh:
        raw = _unmetafy(raw)
    lines = raw.decode("utf-8", "replace").split("\n")
    if is_zsh:
        i = 0
        while i < len(lines):
            line = lines[i]
            while line.endswith("\\") and i + 1 < len(lines):  # multi-line command
                i += 1
                line = line[:-1] + "\n" + lines[i]
            i += 1
            m = re.match(r": (\d+):\d+;(.*)", line, re.S)
            ts, cmd = (float(m[1]), m[2]) if m else (None, line)
            if cmd.strip():
                yield ts, cmd.rstrip()
    else:
        ts = None
        for line in lines:
            if re.fullmatch(r"#\d{9,}", line):  # HISTTIMEFORMAT timestamps
                ts = float(line[1:])
            elif line.strip():
                yield ts, line.rstrip()
                ts = None
