import pytest

from ghostline import daemon
from ghostline.evaluate import compare
from ghostline.filters import is_risky, is_secret, should_store
from ghostline.model import Model
from ghostline.store import Store, read_history


def top(model, *a, **k):
    best = model.predict(*a, **k)
    return best[0][0] if best else None


def test_learns_what_follows():
    m = Model()
    for _ in range(5):
        m.learn("cd app")
        m.learn("git status", "cd app")
        m.learn("ls", "git status")
    assert top(m, prev="cd app") == "git status"
    assert top(m, "l", prev="cd app") == "ls"
    assert top(m, "zzz") is None


def test_unique_commit_messages_still_teach_push():
    m = Model()
    for i in range(5):
        m.learn(f'git commit -m "change {i}"', "git add .")
        m.learn("git push", f'git commit -m "change {i}"')
        m.learn("ls", "git push")
        m.learn("ls", "ls")
    assert top(m, prev='git commit -m "never seen"') == "git push"


def test_folder_matters():
    m = Model()
    for _ in range(3):
        m.learn("npm test", "ls", "/web")
        m.learn("pytest", "ls", "/ml")
    assert top(m, prev="ls", cwd="/web") == "npm test"
    assert top(m, prev="ls", cwd="/ml") == "pytest"


def test_typos_not_learned_and_risky_not_volunteered():
    m = Model()
    m.learn("gti status", exit_code=127)
    m.learn("rm -rf build")
    assert top(m, "gti") is None
    assert top(m) is None
    assert top(m, "rm") == "rm -rf build"


def test_rescale_keeps_ranking():
    m = Model(half_life=1)
    for _ in range(400):
        m.learn("a1")
        m.learn("b1")
    assert top(m) == "b1"


@pytest.mark.parametrize("cmd", [
    "export API_KEY=abc", "AWS_SECRET_ACCESS_KEY=x aws s3 ls", "mysql -u root -phunter2",
    "curl -H 'Authorization: Bearer abcdefgh12'", "git clone https://me:pw@github.com/x/y",
    "tool --token abc123", "echo ghp_abcdefghijklmnop", "curl -u me:pw https://x.com",
])
def test_secrets(cmd):
    assert is_secret(cmd)


@pytest.mark.parametrize("cmd", [
    "git show 3f786850e387550fdab836ed7e6dc881de23001b", "ls token_utils.py", "psql -p 5432",
    "git push origin main", "python tokenize.py", "docker run -p 80:80 nginx", "export API_KEY=$KEY",
    "curl https://example.com", "conda activate 573", 'git commit -m "add password reset"',
])
def test_not_secrets(cmd):
    assert not is_secret(cmd)


def test_risky():
    for c in ["rm x", "sudo rm -rf /", "ls && rm x", "git push --force", "git reset --hard HEAD~1"]:
        assert is_risky(c), c
    for c in ["git push", "ls 2>/dev/null", "npm run rm", "git checkout main", "docker ps"]:
        assert not is_risky(c), c
    assert not should_store(" ls")


def test_history_files(tmp_path):
    b = tmp_path / ".bash_history"
    b.write_text("#1700000000\nls\npwd\n")
    assert list(read_history(b)) == [(1700000000.0, "ls"), (None, "pwd")]
    z = tmp_path / ".zsh_history"
    z.write_bytes(b": 1700000000:0;ls\n: 1700000001:2;for i in 1\\\ndo x\npwd\n")
    assert list(read_history(z)) == [(1700000000.0, "ls"), (1700000001.0, "for i in 1\ndo x"), (None, "pwd")]


def test_import_once_and_forget(tmp_path):
    f = tmp_path / ".bash_history"
    f.write_text("ls\nexport TOKEN=abc\nsecret-thing\n")
    s = Store(tmp_path / "h.db")
    assert s.import_file(f) == (2, 1)
    assert s.import_file(f) is None
    assert s.forget("secret-thing") == 1
    blob = b"".join(p.read_bytes() for p in tmp_path.glob("h.db*"))
    assert b"secret-thing" not in blob


def test_daemon_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("GHOSTLINE_HOME", str(tmp_path / "d"))
    assert daemon.ask("ping") is None
    assert daemon.start()
    try:
        for _ in range(3):
            daemon.ask("log", "s", "/p", "0", "5", "cd p")
            daemon.ask("log", "s", "/p", "0", "5", "echo héllo\tx")
        daemon.ask("log", "s", "/p", "0", "5", "cd p")
        daemon.ask("log", "s", "/p", "127", "5", "ehco")
        assert daemon.ask("predict", "s", "/p", "") == "echo héllo\tx"
        addr = tmp_path / "d" / "daemon.addr"
        assert addr.stat().st_mode & 0o077 == 0
        real = addr.read_text()
        addr.write_text(real.split()[0] + " wrong")
        assert daemon.ask("predict", "s", "/p", "") is None
        addr.write_text(real)
    finally:
        assert daemon.stop()


def test_eval_beats_last_match_on_a_routine():
    routine = ["cd p", "git pull", "pytest", "git push"]
    events = [(routine[i % 4], routine[(i - 1) % 4], None, 0) for i in range(200)]
    r = compare(events)
    assert r["ghostline"]["blank"] == 1.0
    assert r["ghostline"]["saved"] > r["last match (fish, zsh)"]["saved"]


def test_repo_in_prompt(tmp_path):
    import subprocess
    from pathlib import Path
    import ghostline

    glue = Path(ghostline.__file__).parent / "ghostline.bash"

    def repo(where):
        script = f'source "{glue}"; __ghostline_find_repo; printf "%s" "$__ghostline_repo$__ghostline_branch"'
        return subprocess.run(["bash", "-c", script], cwd=where, capture_output=True, text=True).stdout

    app, deep, outside = tmp_path / "my app", tmp_path / "my app" / "a" / "b", tmp_path / "other"
    deep.mkdir(parents=True)
    outside.mkdir()
    (app / ".git").mkdir()
    head = app / ".git" / "HEAD"
    head.write_text("ref: refs/heads/feature/login\n")
    assert repo(deep) == repo(app) == "my app (feature/login) "
    head.write_text("3f786850e387550fdab836ed7e6dc881de23001b\n")
    assert repo(app) == "my app (3f78685) "
    assert repo(outside) == ""
    (outside / ".git").write_text("gitdir: ../my app/.git\n")
    assert repo(outside) == "other (3f78685) "
