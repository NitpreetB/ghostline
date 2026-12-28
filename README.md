# Ghostline

Faint command suggestions in bash, learned only from your own history.
The best guess appears before you type, and updates with every letter.

| Key | What it does |
|---|---|
| Right arrow or End | Take the suggestion (it does not run until you press Enter) |
| Any letter | Update the suggestion |
| Enter on an empty line | Ignore the suggestion |
| Ctrl-G | Hide the suggestion |

## Install the Mac app

```
bash install-app.sh
```

This installs bash 5 and Node with Homebrew if you don't have them, builds `Ghostline.app` on your
Mac, and puts it in Applications.

## Update

```
bash update.sh
```

This pulls the latest code from GitHub and reinstalls only what changed. Your learned history is kept.
To try your own edits without pulling, run `bash update.sh --no-pull`.

| Shortcut | What it does |
|---|---|
| Cmd-T, Cmd-N, Cmd-W | New tab, new window, close tab |
| Cmd-1 to Cmd-9 | Go to that tab |
| Cmd-Shift-] and Cmd-Shift-[ | Next and previous tab |
| Cmd-K | Clear |
| Cmd-= , Cmd-- , Cmd-0 | Bigger, smaller, normal text |
| Cmd-click | Open a link |

## Or use it inside another terminal

`brew install bash`, then `sh install.sh`, then run `/opt/homebrew/bin/bash` in iTerm2 or Terminal.

## Prompt

Inside a git repository the prompt starts with the repo name and branch, like `ghostline (main)`.
To turn it off, put `GHOSTLINE_REPO=0` in `~/.bashrc` above the ghostline block.

## Commands

```
ghostline eval                  how good are the guesses on my history?
ghostline predict "git "        top guesses with their scores
ghostline predict --prev "git add ."
ghostline stats                 what is stored
ghostline forget "some command" erase it from Ghostline's database
ghostline restart               after editing the code
```

## How it is laid out

| File | Job |
|---|---|
| `model.py` | The predictor. Start here for the ML work |
| `evaluate.py` | Replays history and scores a model |
| `filters.py` | What is never stored, and what is never suggested unprompted |
| `store.py` | SQLite database and history import |
| `daemon.py` | Background process that answers bash |
| `ghostline.bash` | Connects bash and ble.sh to the background process |
| `cli.py` | The `ghostline` command |
| `app/main.js` | The Mac app: windows, menus, one bash per tab |
| `app/renderer.js` | The Mac app: tabs and terminal drawing |

To try a new model, write a class with the same `learn` and `predict` methods as `Model`
and add it to `compare()` in `evaluate.py`.

## Privacy

Nothing leaves your computer. Commands that look like they hold a password or key are not
stored, and neither is anything typed with a leading space. The check is pattern matching,
so it can miss unusual secrets; use `ghostline forget` for those.

## Uninstall

`ghostline stop`, delete the ghostline block from `~/.bashrc`, then remove `Ghostline.app`,
`~/.local/share/ghostline`, `~/.local/share/blesh` and `~/.local/bin/ghostline`.

## Tests

`python3 -m pip install pytest && python3 -m pytest`
