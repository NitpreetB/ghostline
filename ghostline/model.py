"""The V1 model: recency-weighted counts, blended across four contexts.

For each candidate command we ask four questions and add up the answers:
  prev    how often did it follow this exact previous command?
  shape   how often did it follow this KIND of command (e.g. any `git commit`)?
  cwd     how often is it run in this folder?
  all     how often is it run at all?
Older commands count for less: a command's weight halves every `half_life`
commands. Learning is one counter update, so there is no training step to wait for.
"""
import re
from bisect import bisect_left
from collections import defaultdict
from typing import Optional

from .filters import is_risky

NOT_RUN = (126, 127)  # exit codes for "not runnable" and "not found", i.e. a typo
START = "<start>"  # the "previous command" of a fresh terminal
WEIGHTS = {"prev": 0.40, "shape": 0.20, "cwd": 0.25, "all": 0.15}


def shape(cmd: str) -> str:
    """`git commit -m "fix"` -> `git commit`; `python train.py` -> `python`."""
    words = cmd.split()
    if words and words[0] == "sudo":
        words = words[1:]
    if len(words) > 1 and re.fullmatch(r"[a-z][a-z-]*", words[1]):
        return " ".join(words[:2])
    return words[0] if words else ""


class Model:
    def __init__(self, weights=None, half_life: float = 500):
        self.weights = weights or WEIGHTS
        self.growth = 2 ** (1 / half_life)
        self.now = 1.0  # weight given to the next event; grows instead of decaying the past
        self.counts = defaultdict(lambda: defaultdict(float))  # (context, value) -> cmd -> weight
        self.totals = defaultdict(float)
        self.sorted_cmds = []  # for fast prefix lookup

    def _keys(self, prev: str, cwd: Optional[str]):
        yield "prev", prev
        yield "shape", shape(prev)
        if cwd:
            yield "cwd", cwd
        yield "all", ""

    def learn(self, cmd: str, prev: str = START, cwd: Optional[str] = None, exit_code: Optional[int] = 0):
        if "\n" in cmd or exit_code in NOT_RUN:
            return
        weight = self.now * (1.0 if exit_code in (0, 130, None) else 0.5)
        if cmd not in self.counts[("all", "")]:
            self.sorted_cmds.insert(bisect_left(self.sorted_cmds, cmd), cmd)
        for key in self._keys(prev, cwd):
            self.counts[key][cmd] += weight
            self.totals[key] += weight
        self.now *= self.growth
        if self.now > 1e100:
            self._rescale()

    def _rescale(self):
        for key, row in self.counts.items():
            for cmd in row:
                row[cmd] /= self.now
            self.totals[key] /= self.now
        self.now = 1.0

    def _matches(self, prefix: str):
        if not prefix:
            return self.sorted_cmds
        i = j = bisect_left(self.sorted_cmds, prefix)
        while j < len(self.sorted_cmds) and self.sorted_cmds[j].startswith(prefix):
            j += 1
        return self.sorted_cmds[i:j]

    def predict(self, prefix: str = "", prev: str = START, cwd: Optional[str] = None, k: int = 1):
        """Return up to k (command, score) pairs that start with `prefix`, best first."""
        rows = []
        for key in self._keys(prev, cwd):
            total = self.totals.get(key, 0.0)
            if total:
                seen = total / self.now  # effective number of recent examples
                trust = seen / (seen + 1)  # one example is a hint, ten are evidence
                rows.append((self.counts[key], self.weights[key[0]] * trust / total))
        scored = []
        for cmd in self._matches(prefix):
            if cmd != prefix:
                score = sum(row.get(cmd, 0.0) * scale for row, scale in rows)
                scored.append((score, cmd))
        scored.sort(reverse=True)
        out = []
        for score, cmd in scored:
            if prefix or not is_risky(cmd):
                out.append((cmd, score))
                if len(out) == k:
                    break
        return out
