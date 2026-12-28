"""Rules for what we never store, and what we never suggest unprompted."""
import re

_SECRET = re.compile(
    r"""
    \w*(?:token|secret|passw(?:or)?d|passwd|api_?key|access_?key|private_?key|credential)\w*\s*[=:]\s*["']?[^\s"'$]
    | --?(?:password|passwd|token|secret|api-?key|access-?key)[=\s]+["']?[^\s"'$-]
    | \b(?:authorization|x-api-key)\s*:
    | \bbearer\s+[\w.~+/-]{8,}
    | ://[^/\s:@]+:[^/\s@$]+@                        # user:password@host
    | \b(?:mysql|mysqldump|mariadb)\b.*\s-p[^\s]      # mysql -phunter2
    | \bsshpass\b
    | \bcurl\b.*\s(?:-u|--user)[=\s]*["']?[^\s:]+:[^\s$]
    | \b(?:ghp|gho|ghs|ghu)_\w{10,} | \bgithub_pat_\w+ | \bglpat-[\w-]+
    | \bsk-[\w-]{12,} | \bxox[abprs]-[\w-]+ | \bA(?:KIA|SIA)[A-Z0-9]{12,}
    | \beyJ[\w-]{10,}\.[\w-]+                        # JWT
    | -----BEGIN
    """,
    re.I | re.X,
)
_LONG = re.compile(r"[A-Za-z0-9_+]{32,}")

_RISKY = re.compile(
    r"""
    (?:^|[;&|(]\s*)(?:sudo\s+(?:-\S+\s+)*)?
    (?: (?:rm|dd|mkfs\S*|shred|truncate|shutdown|reboot|halt|killall|pkill)\b
      | git\s+(?:push\b.*\s(?:-f\b|--force)|reset\s+--hard|clean\b|branch\s+-D|checkout\s+(?:--\s|\.))
      | (?:docker|podman)\s+(?:system|volume|image|container)\s+prune
      | (?:kubectl|terraform)\s+(?:delete|destroy)
    )
    | \bdrop\s+(?:table|database)\b | (?<![>&\d])>\s*/dev/(?!null)
    """,
    re.I | re.X,
)


def is_secret(cmd: str) -> bool:
    """True if the command looks like it contains a credential."""
    if _SECRET.search(cmd):
        return True
    # A long run mixing upper, lower and digits is probably a key.
    # (Git hashes are lowercase only, so they pass.)
    return any(
        re.search("[a-z]", s) and re.search("[A-Z]", s) and re.search("[0-9]", s)
        for s in _LONG.findall(cmd)
    )


def is_risky(cmd: str) -> bool:
    """True if the command destroys things. Not offered on an empty prompt."""
    return bool(_RISKY.search(cmd))


def should_store(cmd: str) -> bool:
    # A leading space is the usual shell convention for "don't remember this".
    return bool(cmd.strip()) and not cmd[0].isspace() and len(cmd) <= 2000 and not is_secret(cmd)
