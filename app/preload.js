// The only things the window is allowed to ask the main process for.
const { contextBridge, ipcRenderer: ipc } = require("electron");
const on = (channel) => (fn) => ipc.on(channel, (_e, ...args) => fn(...args));

contextBridge.exposeInMainWorld("ghostline", {
  open: (size) => ipc.invoke("tab:open", size),
  input: (id, data) => ipc.send("tab:input", id, data),
  drawn: (id, n) => ipc.send("tab:drawn", id, n),
  resize: (id, cols, rows) => ipc.send("tab:resize", id, cols, rows),
  close: (id) => ipc.send("tab:close", id),
  closeWindow: () => ipc.send("window:close"),
  openLink: (url) => ipc.send("link:open", url),
  onData: on("tab:data"),
  onExit: on("tab:exit"),
  onMenu: on("menu"),
});
