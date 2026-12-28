const fleet = (op, data = {}) => api("fleet", { op, ...data });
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
async function monitor(name) {
  const el = $("content");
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
  }),
);
