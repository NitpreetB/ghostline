import argparse
import os
import sys
from pathlib import Path

from . import __version__, daemon
from .store import Store, home


def cmd_init(args):
    daemon.start(wait=0)
    print(f"__ghostline_addr={_quote(str(home() / 'daemon.addr'))}")
    print((Path(__file__).parent / "ghostline.bash").read_text())


def _quote(s):
    return "'" + s.replace("'", "'\\''") + "'"


def cmd_import(args):
    files = [Path(f).expanduser() for f in args.files] or [
        p for p in (Path.home() / ".zsh_history", Path.home() / ".bash_history") if p.exists()
    ]
    if not files:
        print("No ~/.bash_history or ~/.zsh_history found. Ghostline will learn as you go.")
    store = Store()
    for f in files:
        try:
            result = store.import_file(f.resolve())
        except OSError as e:
            print(f"{f}: {e.strerror}", file=sys.stderr)
            return 1
        if result is None:
            print(f"{f}: already imported")
        else:
            print(f"{f}: learned {result[0]} commands, left out {result[1]} (possible secrets or hidden)")
    daemon.ask("reload", timeout=30)


def cmd_predict(args):
    model = Store().build_model()
    kw = {"prev": args.prev} if args.prev else {}
    for cmd, score in model.predict(args.prefix, cwd=args.cwd, k=args.n, **kw):
        print(f"{score:.3f}  {cmd}")


def cmd_eval(args):
    from .evaluate import compare

    events = list(Store().events())
    if len(events) < 50:
        print(f"Only {len(events)} commands so far. Come back after 50 or more.")
        return 1
    results = compare(events)
    print(f"Replayed your last {results['ghostline']['tests']} commands:\n")
    print(f"{'':24}{'right before typing':>21}{'keystrokes saved':>19}")
    for name, r in results.items():
        print(f"{name:24}{r['blank']:>21.1%}{r['saved']:>19.1%}")


def cmd_stats(args):
    store = Store()
    n, unique = store.db.execute("SELECT count(*), count(DISTINCT command) FROM events").fetchone()
    print(f"{n} commands stored, {unique} different")
    for cmd, c in store.db.execute(
        "SELECT command, count(*) c FROM events GROUP BY command ORDER BY c DESC LIMIT 10"
    ):
        print(f"{c:6}  {cmd}")


def cmd_forget(args):
    n = Store().forget(args.command)
    daemon.ask("reload", timeout=30)
    print(f"Forgot {n} run(s) of: {args.command}")


def cmd_status(args):
    pid = daemon.ask("ping")
    print(f"Running (pid {pid})" if pid else "Not running")
    print(f"Data folder: {home()}")
    return 0 if pid else 1


def cmd_start(args):
    ok = daemon.start()
    print("Running" if ok else f"Could not start. See {home() / 'daemon.log'}")
    return 0 if ok else 1


def cmd_stop(args):
    print("Stopped" if daemon.stop() else "Was not running")


def cmd_restart(args):
    daemon.stop()
    return cmd_start(args)


def main(argv=None):
    p = argparse.ArgumentParser(prog="ghostline", description="Guesses your next command from your own history.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="verb", required=True, metavar="command")

    def add(name, fn, help):
        s = sub.add_parser(name, help=help)
        s.set_defaults(fn=fn)
        return s

    add("import", cmd_import, "learn from your existing shell history").add_argument("files", nargs="*")
    s = add("predict", cmd_predict, "show the top guesses and their scores")
    s.add_argument("prefix", nargs="?", default="")
    s.add_argument("--prev", help="pretend this was the previous command")
    s.add_argument("--cwd", default=os.getcwd())
    s.add_argument("-n", type=int, default=5)
    add("eval", cmd_eval, "measure how good the guesses are on your own history")
    add("stats", cmd_stats, "show what is stored")
    add("forget", cmd_forget, "erase a command from the database").add_argument("command")
    add("status", cmd_status, "is the background process running?")
    add("start", cmd_start, "start the background process")
    add("stop", cmd_stop, "stop the background process")
    add("restart", cmd_restart, "restart it, e.g. after editing the code")
    add("init", cmd_init, 'used in ~/.bashrc: eval "$(ghostline init bash)"').add_argument("shell", choices=["bash"])
    add("daemon", lambda a: daemon.run(), "run the background process in the foreground")
    args = p.parse_args(argv)
    try:
        return args.fn(args) or 0
    except BrokenPipeError:
        return 0
