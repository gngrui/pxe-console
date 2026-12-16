const fleet = (op, data = {}) => api("fleet", { op, ...data });
const bases = () =>
  state.images.filter(
    (i) => i.kind === "base" && i.status === "ready" && i.digest,
  );
const baseOptions = () =>
  bases()
    .map(
      (i) =>
        `<option value="${esc(i.version)}">${esc(i.version)} · ${i.digest.slice(0, 10)}</option>`,
    )
    .join("");
function ageScan(i) {
  if (!i.scan_received) return "待完整扫描";
  let t = Math.max(
    0,
    Math.floor((state.server_time || Date.now() / 1000) - i.scan_received),
  );
  return (
    (t < 60
      ? t + " 秒"
      : t < 3600
        ? Math.floor(t / 60) + " 分"
        : Math.floor(t / 3600) + " 小时") + "前"
  );
}
function routing() {
  return (
    '<label>构建成功后</label><select id="routing"><option value="">仅发布，不切换</option><option value="all">切换架构默认镜像</option>' +
    (selected.size
      ? `<option value="selected">绑定已选的 ${selected.size} 台设备</option>`
      : "") +
    "</select>"
  );
}
function targetPlan() {
  const mode = $("routing").value;
  return {
    activate: mode === "all",
    targets: mode === "selected" ? [...selected] : [],
  };
}
function assignment() {
  const ids = [...selected];
  if (!ids.length) return alert("请先勾选设备");
  const ds = state.devices.filter((d) => ids.includes(d.id));
  const arches = new Set(
    ds.map((d) => {
      let a = obj(d.inventory).arch;
      return { x86_64: "amd64", aarch64: "arm64" }[a] || a;
    }),
  );
  modal(`<h2>指定下次启动镜像</h2><p>${ds.map((d) => esc(d.ip)).join("、")}</p>
 <select id="routeVer"><option value="">跟随架构默认</option>${state.images
   .filter(
     (i) => i.status === "ready" && arches.size === 1 && arches.has(i.arch),
   )
   .map((i) => `<option>${esc(i.version)}</option>`)
   .join("")}</select>
 <p>按 UUID 和网卡 MAC 匹配，下次 PXE 引导生效。混合架构只能解除绑定。</p><button id="save">保存策略</button>`);
  $("save").onclick = () =>
    action("fleet", { op: "bind", ids, version: $("routeVer").value });
}
const folded = new Set();
function lineage() {
  const tree = state.images
    .filter((i) => !i.parent)
    .map((i) => ({ ...i, children: [] }));
  for (const i of state.images.filter((i) => i.parent)) {
    let p = tree.find((x) => x.version === i.parent && x.arch === i.arch);
    if (!p) {
      p = {
        version: i.parent,
        arch: i.arch,
        children: [],
        status: "来源已删除",
      };
      tree.push(p);
    }
    p.children.push(i);
  }
  const node = (i, children) => {
    const id = i.arch + "/" + i.version,
      count = children?.length || 0;
    const kind =
      i.kind === "base"
        ? "冻结基础"
        : i.parent
          ? "派生"
          : i.kernel_id
            ? "自编内核"
            : "独立镜像";
    const ready = i.status === "ready";
    const label =
      {
        ready: "就绪",
        queued: "排队",
        building: "构建中",
        failed: "失败",
        blocked: "依赖失败",
        canceled: "已取消",
        interrupted: "已中断",
      }[i.status] || i.status;
    return `<div class="branch">
      ${count ? `<button class="expander" aria-label="切换子版本" aria-expanded="${!folded.has(id)}" data-fold="${esc(id)}">${folded.has(id) ? "▸" : "▾"}</button>` : '<span class="leaf">◇</span>'}
      <div><b>${esc(i.version)}</b><small>${kind} · ${esc(i.arch)} · ${i.kernel_id ? "K" + i.kernel_id : i.kind === "base" ? "Debian 官方内核" : "默认 / 外部"}${count ? " · " + count + " 个派生版本" : ""}</small></div>
      <span class="pill ${ready ? "good" : ""}">${esc(label)}</span>
      <div>${bases().some((x) => x.id === i.id) ? `<button data-derive="${i.id}">派生</button> ` : ""}${i.id ? `<button data-inspect="${i.id}">属性</button>` : ""}</div></div>`;
  };
  const html =
    '<div class="panel family"><div class="toolbar"><strong>镜像谱系</strong>　' +
    tree.length +
    " 个来源 · " +
    state.images.filter((i) => i.parent).length +
    " 个派生版本</div>" +
    (tree
      .map(
        (p) =>
          "<section>" +
          node(p, p.children) +
          (folded.has(p.arch + "/" + p.version)
            ? ""
            : p.children
                .map((x) => '<div class="child">' + node(x) + "</div>")
                .join("")) +
          "</section>",
      )
      .join("") || "<p>尚无镜像</p>") +
    (bases().length
      ? ""
      : "<p>暂无可派生的基础镜像。请在「镜像管理 → 构建版本」选择「冻结基础镜像」。已有独立镜像保持不变。</p>") +
    "</div>";
  if (
    $("content").querySelector(".family")?.dataset.key !==
    JSON.stringify([state.images, [...folded]])
  ) {
    $("content").innerHTML = html;
    $("content").firstChild.dataset.key = JSON.stringify([
      state.images,
      [...folded],
    ]);
    document.querySelectorAll("[data-fold]").forEach(
      (b) =>
        (b.onclick = () => {
          const k = b.dataset.fold;
          folded.has(k) ? folded.delete(k) : folded.add(k);
          lineage();
        }),
    );
  }
}
async function monitor(name) {
  const el = $("content");
  if (name === "tree") return lineage();
  if (el.dataset.monitor !== name || !el.querySelector(".fleetview"))
    el.innerHTML = '<div class="panel fleetview">正在读取…</div>';
  el.dataset.monitor = name;
  const panel = el.querySelector(".fleetview");
  if (name === "storage") {
    if (panel.dataset.loaded) return;
    panel.dataset.loaded = "yes";
    let data;
    try {
      data = await fleet("storage");
    } catch (err) {
      panel.innerHTML =
        "<button data-reload>重新统计</button> " + esc(err.message);
      return;
    }
    const size = (n) => (n == null ? "—" : (n / 2 ** 30).toFixed(2) + " GiB");
    panel.innerHTML =
      '<div class="toolbar"><button data-reload>重新统计</button> 同一分区的剩余空间不可累加</div>' +
      table(
        ["类别", "路径", "占用", "分区剩余"],
        data.rows.map(([n, p, s, f]) => tr([n, esc(p), size(s), size(f)])),
      ) +
      "<h3>构建工作目录</h3><p>成功后自动清理，异常退出或挂载未释放时保留。</p>" +
      (data.work.length
        ? table(
            ["工作目录", "操作"],
            data.work.map((n) =>
              tr([esc(n), `<button data-clean="${esc(n)}">清理</button>`]),
            ),
          )
        : "<p>没有待清理的工作目录。</p>");
    return;
  }
  const ks = await fleet("tasks");
  const rows = [
    ...state.images.map((x) => ({ ...x, task: "image" })),
    ...ks.map((x) => ({ ...x, task: "kernel" })),
  ].sort((a, b) => b.created - a.created);
  panel.innerHTML =
    "<p>内核和镜像共用一条队列，优先执行最早提交且依赖已就绪的任务。</p>" +
    table(
      ["编号", "名称", "依赖", "状态", "提交时间", "操作"],
      rows.map((r) => {
        let k = r.task === "kernel",
          id = (k ? "K" : "I") + r.id;
        return tr([
          id,
          esc(r.name || r.version),
          r.kernel_id ? "K" + r.kernel_id : "—",
          esc(
            {
              queued: "等待",
              ready: "成功",
              failed: "失败",
              building: "运行中",
              blocked: "依赖失败",
              canceled: "已取消",
            }[r.status] || r.status,
          ),
          date(r.created),
          `<button data-tasklog="${id}">日志</button>` +
            (r.status === "queued"
              ? `<button data-withdraw="${id}">撤回</button>`
              : ""),
        ]);
      }),
    );
}
document.addEventListener(
  "click",
  safe(async (e) => {
    const a = e.target.closest("button")?.dataset;
    if (!a) return;
    if (a.assign !== undefined) return assignment();
    if (a.reload !== undefined || a.clean) {
      if (a.clean) {
        if (!confirm("清理工作目录 " + a.clean + "？")) return;
        await fleet("clean", { name: a.clean });
      }
      $("content").replaceChildren();
      return monitor("storage");
    }
    if (a.tasklog) {
      const id = Number(a.tasklog.slice(1));
      const log = a.tasklog.startsWith("K")
        ? (await compilation("log", { id })).text
        : (await api("log?id=" + id)).log;
      return modal(
        "<h2>任务日志</h2><pre>" + esc(log || "等待启动") + "</pre>",
        true,
      );
    }
    if (a.withdraw)
      return action("fleet", {
        op: "cancel",
        kind: a.withdraw.startsWith("K") ? "kernel" : "image",
        id: +a.withdraw.slice(1),
      });
    if (!(a.derive || a.inspect || a.unlock) || !Array.isArray(state.images))
      return;
    const i = state.images.find(
      (x) => x.id === +(a.derive || a.inspect || a.unlock),
    );
    if (!i) return;
    if (a.derive) return image(false, 0, i.version);
    if (a.unlock && confirm("解除冻结后不能再作为派生基础，已有派生版本保留。"))
      return action("fleet", { op: "unlock", id: i.id });
    if (a.inspect)
      modal(
        `<h2>${esc(i.version)}</h2><p>来源　${esc(i.parent || "独立镜像")}</p><p>内核　${i.kernel_id ? "K" + i.kernel_id : "默认 / 外部"}</p><p>文件系统与清单指纹</p><pre>${esc(i.digest || "未记录")}</pre>${i.kind === "base" ? `<button data-unlock="${i.id}">解除冻结</button>` : ""}`,
      );
  }),
);
function presets() {
  const arch = $("arch").value;
  const items = state.presets.filter((p) => p.arch === arch);
  $("presetBar").innerHTML =
    '<select id="presets"><option value="">软件包预设</option>' +
    items
      .map((p, n) => `<option value="${n}">${esc(p.name)}</option>`)
      .join("") +
    '</select><button id="keepPreset">另存</button><button id="dropPreset">删除</button>';
  const item = () => items[$("presets").value];
  const fields = () => [...document.querySelectorAll("#choices input")];
  $("presets").onchange = () => {
    if (!item()) return;
    const v = JSON.parse(item().vals);
    if (v.apt.includes("pxe-stream")) v.local.push("pxe-stream");
    fields()
      .filter((f) => !f.disabled)
      .forEach((f) => (f.checked = v[f.dataset.src].includes(f.value)));
    $("packages").value = v.packages || "";
  };
  async function save(name, remove) {
    const values = { packages: $("packages").value };
    for (const k of ["apt", "local"])
      values[k] = fields()
        .filter((f) => f.checked && f.dataset.src === k)
        .map((f) => f.value);
    await fleet("preset", { name, arch, values, remove });
    state.presets = (await api("state")).presets;
    presets();
  }
  $("keepPreset").onclick = safe(() => {
    let n = prompt("预设名称");
    if (n && (!items.some((p) => p.name === n) || confirm("覆盖同名预设？")))
      return save(n, false);
  });
  $("dropPreset").onclick = safe(() => {
    if (item() && confirm("删除当前预设？")) return save(item().name, true);
  });
}
