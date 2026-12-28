// The app's main process: windows, menus, and one real bash per tab.
const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require("electron");
const { execFile, execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const pty = require("node-pty");

const isMac = process.platform === "darwin";
const HIGH_WATER = 500_000; // pause bash when this much output is waiting to be drawn
const tabs = new Map(); // id -> { proc, contents, pending }
let nextId = 1;
let quitting = false;

function findBash() {
  for (const p of ["/opt/homebrew/bin/bash", "/usr/local/bin/bash", "/bin/bash"]) {
    try {
      execFileSync(p, ["--norc", "-c", "((BASH_VERSINFO[0] >= 5))"], { stdio: "ignore" });
      return p;
    } catch {}
  }
  return null;
}

// Apps opened from the Dock get a bare PATH, so ask the login shell for the real one.
const userPath = new Promise((resolve) => {
  const fallback = `/opt/homebrew/bin:/usr/local/bin:${process.env.PATH}`;
  execFile(process.env.SHELL || "/bin/zsh", ["-ilc", 'printf "<<%s>>" "$PATH"'],
    { timeout: 5000, env: { ...process.env, TERM: "dumb" } },
    (_err, out) => resolve(/<<(.+)>>/.exec(out || "")?.[1] || fallback)
  ).stdin?.end();
});

function isBusy(tab) {
  return !/^-?bash$/.test(path.basename(tab.proc.process || "bash"));
}

function confirmClose(win, busy) {
  if (!busy.length) return true;
  const names = [...new Set(busy.map((t) => t.proc.process))].join(", ");
  return dialog.showMessageBoxSync(win, {
    type: "warning", buttons: ["Close", "Cancel"], defaultId: 0, cancelId: 1,
    message: `Still running: ${names}`, detail: "Closing will stop it.",
  }) === 0;
}

function owned(event, id) {
  const tab = tabs.get(id);
  return tab && tab.contents === event.sender ? tab : null;
}

ipcMain.handle("tab:open", async (event, { cols, rows }) => {
  const bash = findBash();
  if (!bash) return { error: "Ghostline needs bash 5. Run: brew install bash" };
  const env = { ...process.env, PATH: await userPath, TERM: "xterm-256color", COLORTERM: "truecolor",
    TERM_PROGRAM: "Ghostline", LANG: process.env.LANG || "en_US.UTF-8", SHELL: bash };
  const proc = pty.spawn(bash, [], { name: "xterm-256color", cols, rows, cwd: os.homedir(), env });
  const id = nextId++;
  const tab = { proc, contents: event.sender, pending: 0 };
  tabs.set(id, tab);
  const send = (...msg) => { if (!tab.contents.isDestroyed()) tab.contents.send(...msg); };
  proc.onData((data) => {
    tab.pending += data.length;
    if (tab.pending > HIGH_WATER) proc.pause();
    send("tab:data", id, data);
  });
  proc.onExit(() => { tabs.delete(id); send("tab:exit", id); });
  return { id };
});
ipcMain.on("tab:drawn", (e, id, n) => {
  const tab = owned(e, id);
  if (!tab) return;
  tab.pending -= n;
  if (tab.pending < HIGH_WATER / 2) tab.proc.resume();
});
ipcMain.on("tab:input", (e, id, data) => owned(e, id)?.proc.write(data));
ipcMain.on("tab:resize", (e, id, cols, rows) => owned(e, id)?.proc.resize(cols, rows));
ipcMain.on("tab:close", (e, id) => {
  const tab = owned(e, id);
  if (tab && confirmClose(BrowserWindow.fromWebContents(e.sender), isBusy(tab) ? [tab] : [])) tab.proc.kill();
});
ipcMain.on("window:close", (e) => BrowserWindow.fromWebContents(e.sender)?.close());
ipcMain.on("link:open", (_e, url) => { if (/^https?:\/\//i.test(url)) shell.openExternal(url); });

function newWindow() {
  const win = new BrowserWindow({
    width: 900, height: 580, minWidth: 360, minHeight: 200, backgroundColor: "#15171c",
    titleBarStyle: "hiddenInset", trafficLightPosition: { x: 14, y: 12 },
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: true },
  });
  const contents = win.webContents;
  contents.setWindowOpenHandler(() => ({ action: "deny" }));
  contents.on("will-navigate", (e) => e.preventDefault());
  const mine = () => [...tabs.values()].filter((t) => t.contents === contents);
  win.on("close", (e) => {
    if (!quitting && !confirmClose(win, mine().filter(isBusy))) e.preventDefault();
  });
  contents.on("destroyed", () => mine().forEach((t) => t.proc.kill()));
  win.loadFile(path.join(__dirname, "index.html"));
  return win;
}

function buildMenu() {
  const tell = (action) => (_item, win) => (win ? win.webContents.send("menu", action) : action === "new-tab" && newWindow());
  const item = (label, accelerator, action) => ({ label, accelerator, click: tell(action) });
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    ...(isMac ? [{ role: "appMenu" }] : []),
    { label: "Shell", submenu: [
      { label: "New Window", accelerator: "CmdOrCtrl+N", click: newWindow },
      item("New Tab", "CmdOrCtrl+T", "new-tab"),
      { type: "separator" },
      item("Close Tab", "CmdOrCtrl+W", "close-tab"),
    ] },
    { label: "Edit", submenu: [
      { role: "copy" }, { role: "paste" }, { role: "selectAll" },
      { type: "separator" },
      item("Clear", "CmdOrCtrl+K", "clear"),
    ] },
    { label: "View", submenu: [
      item("Bigger Text", "CmdOrCtrl+=", "bigger"),
      item("Smaller Text", "CmdOrCtrl+-", "smaller"),
      item("Normal Text", "CmdOrCtrl+0", "normal"),
      { type: "separator" }, { role: "togglefullscreen" },
    ] },
    { label: "Window", submenu: [
      item("Next Tab", "CmdOrCtrl+Shift+]", "next-tab"),
      item("Previous Tab", "CmdOrCtrl+Shift+[", "previous-tab"),
      { type: "separator" },
      ...[1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => item(`Tab ${n}`, `CmdOrCtrl+${n}`, `tab-${n}`)),
      { type: "separator" }, { role: "minimize" }, { role: "zoom" },
    ] },
  ]));
}

app.on("before-quit", (e) => {
  const busy = [...tabs.values()].filter(isBusy);
  if (!quitting && !confirmClose(BrowserWindow.getFocusedWindow() ?? undefined, busy)) e.preventDefault();
  else quitting = true;
});
app.on("window-all-closed", () => { if (!isMac || quitting) app.quit(); });
app.on("activate", () => { if (!BrowserWindow.getAllWindows().length) newWindow(); });
app.whenReady().then(() => { buildMenu(); newWindow(); });
