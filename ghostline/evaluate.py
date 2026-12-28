"""Replay the last part of your history in order and score the guesses.

At every step the model only knows what came before, exactly as it would live.
"""
from .model import Model


class LastMatch:
    """What fish and zsh-autosuggestions do: the newest command with this prefix."""

    def __init__(self):
        self.seen = {}

    def learn(self, cmd, *_):
        self.seen.pop(cmd, None)
        self.seen[cmd] = True

    def predict(self, prefix, *_):
        if prefix:
            for cmd in reversed(self.seen):
                if cmd.startswith(prefix) and cmd != prefix:
                    return [(cmd, 1.0)]
        return []


def score(events, model, test_share=0.2):
    split = int(len(events) * (1 - test_share))
    for e in events[:split]:
        model.learn(*e)
    tests = blank_hits = letters = saved = 0
    for cmd, prev, cwd, code in events[split:]:
        if "\n" not in cmd:
            tests += 1
            letters += len(cmd)
            for typed in range(len(cmd)):
                best = model.predict(cmd[:typed], prev, cwd)
                if best and best[0][0] == cmd:
                    blank_hits += typed == 0
                    saved += max(0, len(cmd) - typed - 1)  # the arrow key costs one press
                    break
        model.learn(cmd, prev, cwd, code)
    return {
        "tests": tests,
        "blank": blank_hits / tests if tests else 0.0,
        "saved": saved / letters if letters else 0.0,
    }


def compare(events):
    return {"ghostline": score(events, Model()), "last match (fish, zsh)": score(events, LastMatch())}
