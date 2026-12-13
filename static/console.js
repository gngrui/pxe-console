const icons = {
  server: "M3 3h18v7H3zM3 14h18v7H3zM6 6h2m-2 11h2",
  info: "M2 3h20v14H2zM12 17v4m-5 0h10M6 13V9m5 4V6m5 7v-3",
  term: "M2 4h20v16H2zM6 9l3 3-3 3m6 0h6",
  run: "M5 3l15 9-15 9z",
  refresh: "M21 4v6h-6m6 0a9 9 0 1 0-2 8",
  disc: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0M5 12l1-3 3-3",
  import: "M12 2v13m-5-5 5 5 5-5M3 14v7h18v-7",
  dock: "M2 4h20v16H2zM2 11h20M6 14l2 1.5L6 17",
  code: "M8 6l-6 6 6 6m8-12 6 6-6 6M14 3l-4 18",
  list: "M3 3h18v18H3zM7 8h10m-10 4h10m-10 4h7",
};
document
  .querySelectorAll("[data-icon]")
  .forEach((b) =>
    b.insertAdjacentHTML(
      "afterbegin",
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + icons[b.dataset.icon] + '"/></svg>',
    ),
  );
let current = null,
  active = null,
  serial = 0;
const sessions = new Set(),
  dock = $("dock"),
  popup = $("popup");
function updateStatus() {
  $("counts").textContent =
    "设备 " +
    state.devices.length +
    "　在线 " +
    state.devices.filter(online).length +
    "　排队 " +
    state.jobs.filter((j) => j.status === "queued").length;
}
function gotoPage(name) {
  page = name;
  render();
}
function bindRows() {
  document.querySelectorAll("[data-detail]").forEach((b) => {
    const row = b.closest("tr"),
      id = b.dataset.detail;
    function choose() {
      current = id;
      document.querySelectorAll("tr.chosen").forEach((r) => r.classList.remove("chosen"));
      row.classList.add("chosen");
    }
    if (current === id) choose();
    row.onclick = choose;
    row.ondblclick = (e) => {
      if (!e.target.closest("input,button")) b.click();
    };
    row.oncontextmenu = (e) => {
      e.preventDefault();
      choose();
      showMenu("device", e.clientX, e.clientY);
    };
  });
}
function logout() {
  for (const s of sessions) closeSession(s);
  sessionStorage.removeItem("pxe-token");
  token = "";
  state = {};
  selected.clear();
  current = null;
  search = "";
  $("counts").textContent = "";
  $("connection").textContent = "未连接";
  $("content").replaceChildren();
  login();
}
const menus = {
  file: [
    ["刷新", "refresh"],
    ["退出登录", "logout"],
  ],
  device: [
    ["硬件详情", "detail"],
    ["新建 SSH 终端", "ssh"],
    ["下发至此设备", "single"],
  ],
  image: [
    ["构建版本", "build"],
    ["导入已有版本", "import"],
  ],
  view: [...Object.entries(titles).map(([id, name]) => [name, id]), ["显示 / 收起终端", "dock"]],
  help: [["关于 PXE Fleet", "about"]],
};
function showMenu(key, x, y) {
  popup.replaceChildren();
  for (const [name, action] of menus[key]) {
    let b = document.createElement("button");
    b.textContent = name;
    b.onclick = () => run(action);
    popup.append(b);
  }
  popup.hidden = false;
  popup.style.left = Math.max(0, Math.min(x, innerWidth - popup.offsetWidth)) + "px";
  popup.style.top = Math.max(0, Math.min(y, innerHeight - popup.offsetHeight)) + "px";
}
function run(action) {
  popup.hidden = true;
  if (!state.devices) return login();
  if (action in titles) return gotoPage(action);
  if (action === "logout") return logout();
  if (action === "refresh") return refresh();
  if (action === "about")
    return modal(
      "<h2>关于 PXE Fleet</h2><p>PXE Fleet 0.4 · Debian Live 管理控制台</p><p>单击设备行选中，双击查看硬件，右键打开设备菜单。终端支持 Ctrl + Shift + C 复制、Ctrl + Shift + V 粘贴。</p>",
    );
  if (action === "dock") return toggleDock();
  if (["build", "import"].includes(action)) {
    gotoPage("images");
    return image(action === "import");
  }
  const d = state.devices.find((x) => x.id === current);
  if (action === "dispatch" && selected.size) return dispatch();
  if (!d || page !== "devices" || !document.querySelector("tr.chosen")) {
    gotoPage("devices");
    return notice("请先单击设备行选择设备");
  }
  if (action === "detail") return detail(d);
  if (action === "ssh") return ssh(d.id);
  dispatch([d.id]);
}
document.addEventListener("pointerdown", (e) => {
  if (!popup.contains(e.target)) popup.hidden = true;
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") popup.hidden = true;
  const key = { f: "file", d: "device", i: "image", v: "view", h: "help" }[e.key.toLowerCase()];
  if (e.altKey && key && !$("modal").open && !dock.contains(e.target)) {
    e.preventDefault();
    document.querySelector('[data-menu="' + key + '"]').click();
  }
});
document.querySelectorAll("[data-menu]").forEach(
  (b) =>
    (b.onclick = () => {
      const r = b.getBoundingClientRect();
      showMenu(b.dataset.menu, r.left, r.bottom);
    }),
);
document.querySelectorAll("[data-do]").forEach((b) => (b.onclick = () => run(b.dataset.do)));
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => gotoPage(b.dataset.page)));
$("closeModal").onclick = () => $("modal").close();
$("refresh").onclick = refresh;
$("logout").onclick = logout;
$("modal").oncancel = (e) => {
  if ($("key")) e.preventDefault();
};
function fit() {
  if (!active || dock.hidden || !active.screen.clientWidth) return;
  active.fit.fit();
}
new ResizeObserver(fit).observe($("screens"));
function updateTabs() {
  $("toggle").textContent = "终端 " + sessions.size;
  for (const s of sessions) {
    s.tab.classList.toggle("active", active === s);
    s.label.textContent = s.name + " · " + s.status;
    s.screen.style.visibility = s === active ? "visible" : "hidden";
  }
  $("retry").disabled = active?.status !== "断开";
}
function activate(s) {
  active = s;
  dock.hidden = false;
  updateTabs();
  s.tab.scrollIntoView({ block: "nearest", inline: "nearest" });
  fit();
  s.term.focus();
}
function closeSession(s) {
  sessions.delete(s);
  s.socket?.close();
  s.term.dispose();
  s.screen.remove();
  s.tab.remove();
  if (active === s) {
    active = null;
    if (sessions.size) activate([...sessions].at(-1));
    else {
      dock.hidden = true;
      dock.classList.remove("max");
      $("maximize").textContent = "最大化";
    }
  }
  updateTabs();
}
function toggleDock() {
  if (!sessions.size) return notice("请从设备列表打开 SSH 连接");
  if (dock.hidden) activate(active);
  else dock.hidden = true;
}
function resize(s) {
  if (s.socket?.readyState === 1)
    s.socket.send(JSON.stringify({ cols: s.term.cols, rows: s.term.rows }));
}
async function connect(s) {
  s.status = "连接中";
  updateTabs();
  try {
    const { ticket } = await api("terminal", { device: s.id });
    if (!sessions.has(s)) return;
    const ws = (s.socket = new WebSocket(
      (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/terminal",
      ["pxe", ticket],
    ));
    ws.binaryType = "arraybuffer";
    ws.onopen = () => {
      s.status = "已连接";
      resize(s);
      updateTabs();
    };
    ws.onmessage = (e) => {
      const data = new Uint8Array(e.data);
      s.term.write(data, () => {
        if (ws.readyState === 1) ws.send(JSON.stringify({ ack: data.length }));
      });
    };
    ws.onclose = () => {
      if (!sessions.has(s) || s.socket !== ws) return;
      s.status = "断开";
      s.term.write("\r\n[会话已结束，可点击重连]\r\n");
      updateTabs();
    };
  } catch (e) {
    if (sessions.has(s)) {
      s.status = "断开";
      s.term.writeln(e.message);
      updateTabs();
    }
  }
}
function ssh(id) {
  const d = state.devices.find((x) => x.id === id);
  if (!d) return;
  const s = {
    id,
    name: d.ip + " #" + ++serial,
    term: new Terminal({
      cursorBlink: true,
      fontSize: 14,
      fontFamily: 'Consolas,"DejaVu Sans Mono",monospace',
      scrollback: 5000,
      theme: { background: "#101820", foreground: "#e5eef7" },
    }),
    fit: new FitAddon.FitAddon(),
  };
  s.tab = document.createElement("div");
  s.tab.innerHTML = '<button></button><button aria-label="关闭终端">×</button>';
  s.tab.title = "root@" + d.ip + " / " + d.serial;
  s.label = s.tab.firstChild;
  s.label.onclick = () => activate(s);
  s.tab.lastChild.onclick = () => closeSession(s);
  $("tabs").append(s.tab);
  s.screen = document.createElement("div");
  $("screens").append(s.screen);
  sessions.add(s);
  dock.hidden = false;
  s.term.loadAddon(s.fit);
  s.term.open(s.screen);
  s.term.onResize(() => resize(s));
  s.term.onData((text) => {
    if (s.socket?.readyState !== 1) return;
    const bytes = new TextEncoder().encode(text);
    if (bytes.length + s.socket.bufferedAmount > 524288) return alert("输入过大，请分段粘贴");
    for (let i = 0; i < bytes.length; i += 16384) s.socket.send(bytes.subarray(i, i + 16384));
  });
  s.term.attachCustomKeyEventHandler((e) => {
    if (e.ctrlKey && e.shiftKey && e.code === "KeyC") {
      if (e.type === "keydown") copySelection();
      return false;
    }
    return !(e.ctrlKey && e.shiftKey && e.code === "KeyV");
  });
  activate(s);
  connect(s);
}
async function copySelection() {
  const text = active?.term.getSelection();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand("copy");
    area.remove();
    active.term.focus();
  }
}
$("copy").onclick = copySelection;
$("toggle").onclick = $("collapse").onclick = toggleDock;
$("retry").onclick = () => {
  active.term.reset();
  connect(active);
  active.term.focus();
};
$("maximize").onclick = () => {
  $("maximize").textContent = dock.classList.toggle("max") ? "还原" : "最大化";
  fit();
  active.term.focus();
};
const split = $("split");
split.onpointerdown = (e) => split.setPointerCapture(e.pointerId);
split.onpointermove = (e) => {
  if (split.hasPointerCapture(e.pointerId)) dock.style.height = innerHeight - e.clientY - 24 + "px";
};
split.onkeydown = (e) => {
  if (["ArrowUp", "ArrowDown"].includes(e.key))
    dock.style.height = dock.offsetHeight + (e.key === "ArrowUp" ? 24 : -24) + "px";
};
window.addEventListener("pagehide", () => {
  for (const s of sessions) closeSession(s);
});
if (token) refresh();
else login();
setInterval(() => {
  if (token && !$("modal").open) refresh();
}, 3000);
