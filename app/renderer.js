// The window: draws tabs and terminals. Each tab's bash lives in main.js.
const api = window.ghostline;
const FONT = 13;
const tabs = []; // { id, term, fit, screen, button }
let current = null;
let fontSize = FONT;

const theme = {
  background: "#15171c", foreground: "#d8dbe2", cursor: "#d8dbe2", cursorAccent: "#15171c",
  selectionBackground: "#3a4358",
  black: "#262a33", red: "#ef7a85", green: "#8fcf8a", yellow: "#e6c274",
  blue: "#7fb0f5", magenta: "#c79bf0", cyan: "#6fcbd0", white: "#d8dbe2",
  brightBlack: "#737a88", brightRed: "#ff98a1", brightGreen: "#aee3a9", brightYellow: "#f5d692",
  brightBlue: "#a3c8ff", brightMagenta: "#dcbaff", brightCyan: "#95e2e6", brightWhite: "#ffffff",
};

async function openTab() {
  const screen = document.createElement("div");
  screen.className = "screen";
  document.getElementById("screens").append(screen);

  const button = document.createElement("div");
  button.className = "tab";
  button.setAttribute("role", "tab");
  const name = Object.assign(document.createElement("button"), { className: "name", textContent: "bash" });
  const x = Object.assign(document.createElement("button"), { className: "x", textContent: "×" });
  x.setAttribute("aria-label", "Close tab");
  button.append(name, x);
  document.getElementById("tabs").append(button);

  const term = new Terminal({
    theme, fontSize, fontFamily: 'Menlo, "DejaVu Sans Mono", monospace', scrollback: 10000, cursorBlink: true,
  });
  const fit = new FitAddon.FitAddon();
  term.loadAddon(fit);
  term.loadAddon(new WebLinksAddon.WebLinksAddon((e, url) => { if (e.metaKey || e.ctrlKey) api.openLink(url); }));
  term.open(screen);

  const tab = { id: null, term, fit, screen, button };
  tabs.push(tab);
  name.onclick = () => select(tab);
  x.onclick = () => closeTab(tab);
  select(tab);

  term.onTitleChange((title) => { name.textContent = title || "bash"; name.title = title; if (tab === current) document.title = title; });
  const { id, error } = await api.open({ cols: term.cols, rows: term.rows });
  if (error) return term.write(error);
  tab.id = id;
  (early.get(id) || []).forEach((data) => write(tab, data));
  early.delete(id);
  term.onData((data) => api.input(id, data));
  term.onBinary((data) => api.input(id, data));
  term.onResize(({ cols, rows }) => api.resize(id, cols, rows));
  api.resize(id, term.cols, term.rows);
}

// Output can arrive before openTab hears back with the id; hold it until then.
const early = new Map();
function write(tab, data) {
  tab.term.write(data, () => api.drawn(tab.id, data.length));
}
api.onData((id, data) => {
  const tab = tabs.find((t) => t.id === id);
  if (tab) write(tab, data);
  else early.set(id, [...(early.get(id) || []), data]);
});
api.onExit((id) => { const tab = tabs.find((t) => t.id === id); if (tab) removeTab(tab); });

function select(tab) {
  current = tab;
  for (const t of tabs) {
    t.screen.classList.toggle("on", t === tab);
    t.button.setAttribute("aria-selected", t === tab);
  }
  document.title = tab.button.firstChild.textContent;
  tab.fit.fit();
  tab.term.focus();
}

function closeTab(tab) {
  if (tab.id === null) removeTab(tab);
  else api.close(tab.id); // main asks first if something is running, then onExit fires
}

function removeTab(tab) {
  const i = tabs.indexOf(tab);
  tabs.splice(i, 1);
  tab.term.dispose();
  tab.screen.remove();
  tab.button.remove();
  if (!tabs.length) api.closeWindow();
  else if (tab === current) select(tabs[Math.min(i, tabs.length - 1)]);
}

function setFont(size) {
  fontSize = Math.max(8, Math.min(32, size));
  for (const t of tabs) t.term.options.fontSize = fontSize;
  current?.fit.fit();
}

api.onMenu((action) => {
  if (!current) return;
  const step = (n) => select(tabs[(tabs.indexOf(current) + n + tabs.length) % tabs.length]);
  if (action === "new-tab") openTab();
  else if (action === "close-tab") closeTab(current);
  else if (action === "clear") current.term.clear();
  else if (action === "bigger") setFont(fontSize + 1);
  else if (action === "smaller") setFont(fontSize - 1);
  else if (action === "normal") setFont(FONT);
  else if (action === "next-tab") step(1);
  else if (action === "previous-tab") step(-1);
  else if (action.startsWith("tab-")) { const t = tabs[action.slice(4) - 1]; if (t) select(t); }
});

document.getElementById("add").onclick = openTab;
new ResizeObserver(() => current?.fit.fit()).observe(document.getElementById("screens"));
openTab();
