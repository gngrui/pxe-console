const icons = {
  folder:"M2 5h8l2 2h10v13H2zM2 10h20",
  branch: "M8 2h8v6H8zM12 8v4M5 16v-4h14v4M2 16h6v6H2zM16 16h6v6h-6z",
  chip: "M5 5H19V19H5ZM9 9H15V15H9ZM9 2V5M15 2V5M2 9H5M2 15H5M19 9H22M19 15H22M9 19V22M15 19V22",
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
      '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' +
        icons[b.dataset.icon] +
        '"/></svg>',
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
  if ($("navFilter").value) {
    $("navFilter").value = "";
    $("navFilter").dispatchEvent(new Event("input"));
  }
  const section = document
    .querySelector('nav [data-page="' + name + '"]')
    ?.closest("details");
  if (section) section.open = true;
  page = name;
  render();
}
function bindRows() {
  document.querySelectorAll("[data-detail]").forEach((b) => {
    const row = b.closest("tr"),
      id = b.dataset.detail;
    function choose() {
      current = id;
      document
        .querySelectorAll("tr.chosen")
        .forEach((r) => r.classList.remove("chosen"));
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
const menus = {
  file: [
    ["刷新", "refresh"],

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
  view: [
    ...Object.entries(titles).map(([id, name]) => [name, id]),
    ["显示 / 收起终端", "dock"],
  ],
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
  popup.style.left =
    Math.max(0, Math.min(x, innerWidth - popup.offsetWidth)) + "px";
  popup.style.top =
    Math.max(0, Math.min(y, innerHeight - popup.offsetHeight)) + "px";
}
function run(action) {
  popup.hidden = true;
  if (!state.devices) return refresh();
  if (action in titles) return gotoPage(action);

  if (action === "refresh") return $("scanFiles") ? $("scanFiles").click() : refresh();
  if (action === "about")
    return modal(
      "<h2>关于 PXE Fleet</h2><p>PXE Fleet 0.19.6 · Debian Live 管理控制台</p><p>单击设备行选中，双击查看硬件，右键打开设备菜单。终端支持 Ctrl + Shift + C 复制、Ctrl + Shift + V 粘贴。</p>",
    );
  if (action === "dock") return toggleDock();
  if (action==="build"||action==="import")diskTab=false;
  if (["build", "import"].includes(action)) {
    gotoPage("images");
    return image(action === "import");
  }
  const d = state.devices?.find((x) => x.id === current);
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
  const key = { f: "file", d: "device", i: "image", v: "view", h: "help" }[
    e.key.toLowerCase()
  ];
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
document
  .querySelectorAll("[data-do]")
  .forEach((b) => (b.onclick = () => run(b.dataset.do)));
document
  .querySelectorAll("nav button")
  .forEach((b) => (b.onclick = () => gotoPage(b.dataset.page)));
$("closeModal").onclick = () => $("modal").close();
$("refresh").onclick = refresh;

$("modal").oncancel = (e) => {
  if ($("key")) e.preventDefault();
};
function fit() {
  if (!active || active.outputOnly || dock.hidden || !active.screen.clientWidth)
    return;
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
  if (!s.outputOnly) s.term.focus();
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
$("clearShell").onclick=()=>active?.term.clear();
$("localShell").onclick=()=>{
  const name=prompt("会话名 · 输入已有名称可恢复 tmux 会话","lab"+(serial+1));
  if(name) ssh("local:"+name);
};
$("otherSSH").onclick=()=>{
  const host=prompt("SSH · 用户名@主机","geng@");
  if(!host)return;
  if(!/^[a-z_][a-z0-9_-]*@[a-z0-9][a-z0-9.-]*$/i.test(host))return notice("请输入 用户名@主机");
  const s=ssh("local:ssh"+Date.now());
  if(s){s.name=host;s.initial="ssh "+host+"\r";}
};
function toggleDock() {
  if (!sessions.size) return ssh("local:main");
  if (dock.hidden) {
    activate(active);
    if(active?.id==="local:main" && active.status==="断开") connect(active);
  }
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
      (location.protocol === "https:" ? "wss://" : "ws://") +
        location.host +
        "/ws/terminal",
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
      if(s.initial){ws.send(new TextEncoder().encode(s.initial));s.initial=null;}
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
function ssh(id, outputOnly = false) {
  const d = String(id).startsWith("local:") ? {ip:"本地 · "+id.slice(6),serial:"geng"} : state.devices?.find((x) => x.id === id);
  if (!d) return;
  const s = {
    id,
    outputOnly,
    name: d.ip + " #" + ++serial,
    status: outputOnly ? "任务输出" : "连接中",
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
  s.tab.title = (outputOnly ? "任务输出 " : String(id).startsWith("local:") ? "geng@" : "root@") + d.ip + " / " + d.serial;
  s.label = s.tab.firstChild;
  s.label.ondblclick = () => {s.name=prompt("标签名称",s.name)||s.name;updateTabs()};
  s.label.onclick = () => activate(s);
  s.tab.lastChild.onclick = () => closeSession(s);
  $("tabs").append(s.tab);
  s.screen = document.createElement("div");
  $("screens").append(s.screen);
  sessions.add(s);
  dock.hidden = false;
  s.term.loadAddon(s.fit);
  const host = document.createElement("div");
  host.className = "shell";
  s.screen.append(host);
  s.term.open(host);
  s.term.onResize(() => resize(s));
  s.term.onData((text) => {
    if (s.socket?.readyState !== 1) return;
    const bytes = new TextEncoder().encode(text);
    if (bytes.length + s.socket.bufferedAmount > 524288)
      return alert("输入过大，请分段粘贴");
    for (let i = 0; i < bytes.length; i += 16384)
      s.socket.send(bytes.subarray(i, i + 16384));
  });
  s.term.attachCustomKeyEventHandler((e) => {
    if (e.ctrlKey && e.shiftKey && e.code === "KeyC") {
      if (e.type === "keydown") copySelection();
      return false;
    }
    return !(e.ctrlKey && e.shiftKey && e.code === "KeyV");
  });
  activate(s);
  if (!outputOnly) connect(s);
  return s;
}
async function copySelection() {
  const text = window.getSelection()?.toString() || active?.term.getSelection();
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
    if (!active.outputOnly) active.term.focus();
  }
}
$("copy").onclick = copySelection;
$("toggle").onclick = $("collapse").onclick = toggleDock;
$("retry").onclick = () => {
  active.term.reset();
  connect(active);
  if (!active.outputOnly) active.term.focus();
};
$("maximize").onclick = () => {
  $("maximize").textContent = dock.classList.toggle("max") ? "还原" : "最大化";
  fit();
  if (!active.outputOnly) active.term.focus();
};
const split = $("split");
split.onpointerdown = (e) => split.setPointerCapture(e.pointerId);
split.onpointermove = (e) => {
  if (split.hasPointerCapture(e.pointerId))
    dock.style.height = innerHeight - e.clientY - 24 + "px";
};
split.onkeydown = (e) => {
  if (["ArrowUp", "ArrowDown"].includes(e.key))
    dock.style.height =
      dock.offsetHeight + (e.key === "ArrowUp" ? 24 : -24) + "px";
};
window.addEventListener("pagehide", () => {
  for (const s of sessions) closeSession(s);
});
function elapsed(d) {
  const sec = Math.floor(age(d));
  return sec < 60
    ? sec + " 秒前"
    : sec < 3600
      ? Math.floor(sec / 60) + " 分钟前"
      : sec < 86400
        ? Math.floor(sec / 3600) + " 小时前"
        : Math.floor(sec / 86400) + " 天前";
}
function paintPresence() {
  if (!state.devices) return;
  const map = new Map(state.devices.map((d) => [d.id, d]));
  for (const el of document.querySelectorAll(
    "[data-health],[data-age],[data-offline]",
  )) {
    const d = map.get(
      el.dataset.health || el.dataset.age || el.dataset.offline,
    );
    if (!d) continue;
    if (el.dataset.health) el.innerHTML = status(health(d));
    else if (el.dataset.age) {
      el.textContent = elapsed(d);
      el.title = date(d.seen);
    } else el.hidden = health(d) !== "离线";
  }
  const n = $("content").querySelector(".cards .card:nth-child(2) .metric");
  if (n && page === "devices")
    n.textContent = state.devices.filter(online).length;
  updateStatus();
}
let checking = false;
async function checkPresence() {
  if (!state.devices || checking) return;
  checking = true;
  try {
    const rows = await api("presence");
    if (page === "devices" && !$("modal").open &&
        Object.keys(rows).some(id => !state.devices.some(d=>d.id===id))) {
      await refresh();
      return;
    }
    const stamp = $("scanStamp");
    if (stamp && $("modal").open && rows[stamp.dataset.id]) {
      const d = rows[stamp.dataset.id];
      const scan_received = Number(stamp.dataset.stamp);
      state.server_time = d.clock;
      stamp.innerHTML =
        scanLabel(d, {
          scan_received,
          agent_version: d.scan_state ? "0.9" : "",
        }) +
        (d.stamp && d.stamp !== scan_received ? "　有新结果，请刷新详情" : "");
      $("rescanOne").disabled =
        !d.scan_state ||
        d.status !== "在线" ||
        ["pending", "running"].includes(d.scan_state);
    }
    for (const d of state.devices || []) {
      const r = rows[d.id];
      if (r && r.seen >= d.seen)
        Object.assign(d, r, { received: performance.now() });
    }
    paintPresence();
  } catch {
    /* Stale data becomes unknown instead of staying green. */
  } finally {
    checking = false;
  }
}
setInterval(paintPresence, 1000);
setInterval(checkPresence, 1000);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) {
    paintPresence();
    checkPresence();
  }
});
function watchJob(j, existing) {
  const s = existing || ssh(j.device, true);
  if (!s) return;
  s.watching = true;
  s.screen.querySelector(".output")?.remove();
  const panel = document.createElement("section");
  panel.className = "output";
  panel.innerHTML =
    "<div><strong></strong><button>关闭输出</button></div><pre></pre>";
  const title = panel.querySelector("strong"),
    pre = panel.querySelector("pre");
  title.textContent = "任务 #" + j.id + " · 等待领取";
  panel.querySelector("button").onclick = () => {
    s.watching = false;
    if (s.outputOnly) closeSession(s);
    else {
      panel.remove();
      fit();
    }
  };
  if (s.outputOnly) s.screen.querySelector(".shell").hidden = true;
  s.screen.append(panel);
  activate(s);
  async function poll() {
    if (!sessions.has(s) || !panel.isConnected) return;
    try {
      const row = await api("output?id=" + j.id);
      if (!row || row.created !== j.created || row.device !== s.id) {
        title.textContent = "执行记录已删除";
        pre.textContent = "";
        s.watching = false;
        return;
      }
      const results = JSON.parse(row.results);
      const label = {
        queued: "等待领取",
        running: "运行中",
        success: "成功",
        failed: "失败",
        interrupted: "中断",
      }[row.status];
      title.textContent = "#" + row.id + " · " + row.name + " · " + label;
      if (s.outputOnly) {
        s.status = label;
        updateTabs();
      }
      const lines = results.map(
        (r) => "[步骤 " + (r.index + 1) + " · exit " + r.rc + "]\n" + r.output,
      );
      if (row.status === "running")
        lines.push(
          "[步骤 " +
            (results.length + 1) +
            "]\n" +
            ((row.idx === results.length && row.output) || "等待输出…"),
        );
      const text = lines.join("\n").replace(/\x1b\[[0-9;]*m/g, "");
      if (text !== pre.textContent) {
        const follow = pre.scrollHeight - pre.scrollTop - pre.clientHeight < 32;
        pre.textContent = text;
        if (follow) pre.scrollTop = pre.scrollHeight;
      }
      if (!["queued", "running"].includes(row.status)) {
        s.watching = false;
        return;
      }
    } catch {
      title.textContent = "连接中断，正在重试…";
    }
    setTimeout(poll, 700);
  }
  poll();
}
refresh();
setInterval(() => {
  if (!$("modal").open) refresh();
}, 3000);

for (const group of document.querySelectorAll("nav details")) {
  const key = "pxe:nav:" + group.querySelector("summary").textContent;
  group.open =
    localStorage[key] !== "closed" ||
    !!group.querySelector('[data-page="devices"]');
  group.ontoggle = () => {
    if (!$("navFilter").value)
      localStorage[key] = group.open ? "open" : "closed";
  };
  for (const b of group.querySelectorAll("button")) b.title = b.textContent;
}
$("navFilter").oninput = () => {
  const term = $("navFilter").value.trim().toLowerCase();
  for (const g of document.querySelectorAll("nav details")) {
    const key = "pxe:nav:" + g.querySelector("summary").textContent;
    for (const b of g.querySelectorAll("button"))
      b.hidden = !b.textContent.toLowerCase().includes(term);
    g.hidden = !g.querySelector("button:not([hidden])");
    g.open = term ? !g.hidden : localStorage[key] !== "closed";
  }
};
const rail = document.querySelector("aside");
rail.style.width = localStorage["pxe:width"] || "202px";
new ResizeObserver(() => {
  if (innerWidth > 760) localStorage["pxe:width"] = rail.offsetWidth + "px";
}).observe(rail);
