const compilation = (op, data = {}) => api("compile/" + op, data);
const buildLabels = {
  queued: "排队中",
  building: "编译中",
  canceling: "正在取消",
  ready: "可用",
  failed: "失败",
  interrupted: "已中断",
  canceled: "已取消",
};
const shortGit = (hash) => String(hash || "").slice(0, 12);
function checkImageVersion(input) {
  const ok = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$/.test(input.value.trim());
  input.setCustomValidity(
    ok
      ? ""
      : "镜像版本应为 1–64 位，首位为英文字母或数字，仅可使用英文字母、数字、点、短横线及下划线。",
  );
  input.oninput = () => input.setCustomValidity("");
  if (!ok) input.reportValidity();
  return ok;
}
async function kernelOrigin(row) {
  let info;
  try {
    info = await api("kernel/origin", { rev: row.revision });
  } catch (e) {
    return modal(
      "<h2>K" +
        row.id +
        " · 源码来源</h2><p>记录的提交</p><code>" +
        esc(row.revision) +
        "</code><p>当前源码仓库中无法核对该提交。</p><p>" +
        esc(e.message) +
        "</p>",
    );
  }
  const label = info.revision === info.head ? "当前源码" : "历史快照";
  modal(
    "<h2>K" +
      row.id +
      " · " +
      esc(row.name) +
      " · 源码来源</h2><div class='origin102'><strong>" +
      label +
      (info.revision === info.baseline ? " · 原始基线" : "") +
      "</strong><p>" +
      esc(info.date + " · " + info.subject) +
      "</p>" +
      table(
        ["项目", "完整 Git 提交"],
        [
          ["编译使用", info.revision],
          ["父提交", info.parent || "无"],
          ["原始基线", info.baseline],
          ["当前源码", info.head],
        ].map(([key, value]) => tr([key, "<code>" + esc(value) + "</code>"])),
      ) +
      "<h3>相对原始基线修改的文件（" +
      info.count +
      "）</h3>" +
      (info.count > 500 ? "仅列出前 500 个文件" : "") +
      (info.count
        ? "<pre>" + esc(info.paths.join("\n")) + "</pre>"
        : "无文件差异") +
      "</div>",
    true,
  );
}
async function compileForm(pinned) {
  const [src, settings] = await Promise.all([
    api("kernel/status", {}),
    compilation("list"),
  ]);
  if (!src.ready) throw Error("请先在内核管理页导入 Debian 源码");
  if (workspaces.kernel?.dirty?.()) throw Error("请先保存当前编辑的源码");

  if (typeof pinned === "string" && src.history[0][0] !== pinned)
    throw Error("当前源码已更新，请重新核对提交");
  const opts = src.history
    .map(
      ([hash, day, msg]) =>
        '<option value="' +
        hash +
        '">' +
        (hash === src.history[0][0] ? "当前 · " : "") +
        (hash === src.baseline ? "原始基线 · " : "") +
        shortGit(hash) +
        " · " +
        esc(day + " " + msg) +
        "</option>",
    )
    .join("");
  modal(
    '<h2>编译内核 · amd64</h2><label>内核名称（支持中文，内核版本由系统生成）</label><input id="kname" maxlength="64" placeholder="例如 scsi-debug-01"><label>源码快照</label><select id="ksnapshot">' +
      opts +
      (src.history.some(([id]) => id === src.baseline)
        ? ""
        : '<option value="' +
          src.baseline +
          '">原始基线 · ' +
          shortGit(src.baseline) +
          "</option>") +
      '</select><small id="snapFull"></small>' +
      '<label>配置来源</label><select id="kpreset"><option value="">上传目标 Live 系统的配置文件</option>' +
      settings.configs
        .map(
          (n) =>
            '<option value="' +
            esc(n) +
            '">PXE 虚拟机 · ' +
            esc(n) +
            "</option>",
        )
        .join("") +
      '</select><input id="kfile" type="file"><p>建议使用目标机 /boot/config-$(uname -r)。虚拟机配置可能缺少实机驱动。</p>' +
      '<div class="formRow">模式 <select id="kmode"><option value="incremental">增量（首次自动完整）</option><option value="full">完整 · 清空上次缓存</option></select> 并发 <input id="kthreads" type="number" value="3" min="1" max="4"></div>' +
      '<p>每次编译生成独立版本号。关闭调试符号并重置发行版证书路径。仅用于可信测试环境，内核未做 Secure Boot 签名。</p><button class="primary" id="save">开始编译</button>',
  );
  $("dialogContent").insertAdjacentHTML(
    "beforeend",
    '<label><input type="checkbox" id="linkBuild"> 成功后派生镜像</label><div id="chainOpts" hidden><select id="baseFrom">' +
      baseOptions() +
      '</select><label>派生镜像版本（选填）</label><input id="nextImage" maxlength="64" placeholder="留空自动生成，例如 kernel-K3"><small>示例 v0.10-scsi-01，允许英文字母、数字、点、短横线和下划线。</small>' +
      routing() +
      "</div>",
  );
  $("ksnapshot").onchange = () =>
    ($("snapFull").textContent = "Git " + $("ksnapshot").value);
  $("ksnapshot").onchange();
  $("linkBuild").onchange = () =>
    ($("chainOpts").hidden = !$("linkBuild").checked);
  $("kpreset").onchange = () => ($("kfile").hidden = !!$("kpreset").value);
  $("save").onclick = safe(async () => {
    const values = {
      name: $("kname").value.trim(),
      revision: $("ksnapshot").value,
      mode: $("kmode").value,
      jobs: Number($("kthreads").value),
      preset: $("kpreset").value,
    };
    if ($("linkBuild").checked) {
      if (!$("baseFrom").value) throw Error("先完整构建冻结基础镜像");
      if ($("nextImage").value.trim() && !checkImageVersion($("nextImage")))
        return;
      values.derive = {
        arch: "amd64",
        parent: $("baseFrom").value,
        version: $("nextImage").value.trim(),
        ...targetPlan(),
      };
    }
    if (!values.name) throw Error("请输入版本名称");
    if (!values.preset) {
      const file = $("kfile").files[0];
      if (!file || file.size > 1048576)
        throw Error("请选择 1 MiB 以内的配置文件");
      values.config = await file.text();
    }
    const button = $("save");
    button.disabled = true;
    try {
      const r = await compilation("start", values);
      $("modal").close();
      gotoPage("builds");
      workspaces.builds.load(r.id);
    } finally {
      button.disabled = false;
    }
  });
}
function buildPage(root) {
  root.innerHTML =
    '<div class="toolbar"><button class="primary start">＋ 编译内核</button><button class="refresh">刷新</button><button class="clear">清理编译缓存</button><span class="free"></span></div><div class="klist"></div><div class="toolbar"><strong class="logtitle">编译日志</strong><label><input type="checkbox" checked> 自动滚动</label></div><pre class="klog"></pre>';
  const el = (q) => root.querySelector(q),
    log = el(".klog");
  let selectedId = null,
    seq = 0,
    timer,
    disposed = false,
    previous = "";
  root.dispose = () => {
    disposed = true;
    clearTimeout(timer);
  };
  root.load = async (id) => {
    clearTimeout(timer);
    if (disposed || !root.isConnected) return;
    const n = ++seq;
    try {
      const data = await compilation("list");
      if (n !== seq || disposed) return;
      selectedId = id || selectedId;
      const current =
        data.rows.find((row) => row.id === selectedId) || data.rows[0];
      selectedId = current?.id;
      el(".clear").disabled = data.busy;
      el(".free").textContent =
        "缓存分区剩余 " +
        (data.free / 2 ** 30).toFixed(1) +
        " GiB · " +
        data.native +
        (data.demo ? " · 演示模式" : "");
      el(".klist").innerHTML =
        table(
          [
            "编号",
            "名称",
            "内核版本",
            "Git 快照",
            "模式",
            "状态",
            "耗时",
            "操作",
          ],
          data.rows.map((row) => {
            const running = ["building", "canceling"].includes(row.status);
            return tr([
              "K" + row.id,
              esc(row.name),
              esc(row.release || "—"),
              '<button data-origin="' +
                row.id +
                '" title="' +
                esc(row.revision) +
                ' · 查看源码来源"><code>' +
                esc(shortGit(row.revision)) +
                "</code></button>",
              (row.mode === "full" ? "完整" : "增量") + " × " + row.jobs,
              esc(buildLabels[row.status] || row.status),
              Math.max(
                0,
                Math.floor((row.finished || Date.now() / 1000) - row.created),
              ) + " 秒",
              '<button data-info="' +
                row.id +
                '">日志</button>' +
                (running
                  ? '<button data-cancel="' + row.id + '">取消</button>'
                  : (row.status === "ready"
                      ? '<button data-live="' + row.id + '">构建镜像</button>'
                      : "") +
                    '<button class="danger" data-del="' +
                    row.id +
                    '">删除</button>'),
            ]);
          }),
        ) +
        (current
          ? ""
          : '<p class="empty">暂无编译记录。请先在内核管理中导入并保存源码。</p>');
      el(".klist")
        .querySelectorAll("button")
        .forEach((b) => {
          if (Number(b.dataset.info) === selectedId)
            b.closest("tr").classList.add("chosen");
          b.onclick = safe(async () => {
            if (b.dataset.origin)
              return kernelOrigin(
                data.rows.find((r) => r.id === Number(b.dataset.origin)),
              );
            if (b.dataset.info) return root.load(Number(b.dataset.info));
            if (b.dataset.live) return image(false, Number(b.dataset.live));
            const cancel = !!b.dataset.cancel,
              id = Number(b.dataset.cancel || b.dataset.del);
            if (
              !confirm(
                (cancel ? "取消编译" : "删除内核及日志") + " K" + id + "？",
              )
            )
              return;
            await compilation(cancel ? "cancel" : "delete", { id });
            await root.load();
          });
        });
      if (!current) {
        log.textContent = "";
        previous = "";
        el(".logtitle").textContent = "编译日志";
        return;
      }
      el(".logtitle").textContent =
        "K" + current.id + " · " + current.name + " · 日志末尾 180 KB";
      const result = await compilation("log", { id: current.id });
      if (n !== seq || disposed) return;
      const key = current.id + ":" + result.text;
      if (key !== previous) {
        previous = key;
        log.replaceChildren();
        for (const line of result.text.split("\n")) {
          const hit = line.match(/(?:^|\s)([\w./+-]+\.[chS]):(\d+):/);
          if (hit) {
            const b = document.createElement("button");
            b.textContent = line;
            b.onclick = safe(async () => {
              const path = hit[1]
                .replace(/^.*?\/pxe-compiler\/linux\//, "")
                .replace(/^(\.\.\/linux\/|\.\/)/, "");
              const src = await api("kernel/status", {});
              if (src.history[0][0] !== current.revision)
                throw Error(
                  "当前源码已变化，请先核对快照 " + shortGit(current.revision),
                );
              gotoPage("kernel");
              const k = workspaces.kernel;
              await k.ready;
              await k.openFile(path, Number(hit[2]));
            });
            log.append(b, "\n");
          } else log.append(line + "\n");
        }
        if (el("input").checked) log.scrollTop = log.scrollHeight;
      }
    } catch (e) {
      el(".free").textContent = e.message;
    } finally {
      if (!disposed && n === seq && root.isConnected)
        timer = setTimeout(() => root.load(), 2200);
    }
  };
  el(".refresh").onclick = () => root.load();
  el(".start").onclick = safe(compileForm);
  el(".clear").onclick = safe(async () => {
    if (confirm("清理源码副本和编译对象？保留内核版本和编辑仓库。")) {
      await compilation("clear");
      await root.load();
    }
  });
  return root.load();
}
