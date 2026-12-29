let state = {},
  page = "devices",
  selected = new Set(),
  search = "";
const $ = (id) => document.getElementById(id);
const esc = (x) =>
  String(x ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const obj = (x) => {
  try {
    return JSON.parse(x);
  } catch {
    return {};
  }
};
const age = (d) => d.age + (performance.now() - d.received) / 1000;
function health(d) {
  if (!d.received || performance.now() - d.received > 6500) return "未知";
  return age(d) >= d.limit ? "离线" : age(d) >= d.warn ? "心跳延迟" : "在线";
}
const online = (d) => health(d) === "在线";
function badge(d) {
  return '<span data-health="' + d.id + '">' + status(health(d)) + "</span>";
}

const now = () => Date.now() / 1000,
  date = (x) => new Date(x * 1000).toLocaleString();
const status = (x) =>
  '<span class="pill ' +
  (["ready", "success", "在线"].includes(x)
    ? "good"
    : x === "心跳延迟"
      ? "late"
      : ["failed", "interrupted", "离线"].includes(x)
        ? "bad"
        : "") +
  '">' +
  esc(x) +
  "</span>";
const titles = {
  storage: "存储管理",
  tasks: "构建任务",
  devices: "设备管理",
  images: "镜像管理",
  catalog: "软件包管理",
  kernel: "内核管理",
  builds: "内核编译",
  scripts: "文件库",
  workflows: "功能编排",
  jobs: "执行记录",
};
async function api(path, data) {
  let r = await fetch("/api/" + path, {
    signal:
      data === undefined
        ? AbortSignal.timeout(path === "presence" ? 3000 : path.startsWith("image-support?") ? 250000 : 30000)
        : undefined,
    method: data === undefined ? "GET" : "POST",
    headers: {
      "X-PXE-Console": "web",
      "Content-Type": "application/json",
    },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  let j = await r.json();
  if (!r.ok) throw Error(j.error || r.status);
  return j;
}
function notice(x) {
  $("notice").textContent = x || "";
}
async function refresh() {
  try {
    const next = await api("state?compact=1");

    state = next;
    for (const d of state.devices) d.received = performance.now();
    for (const id of selected)
      if (!state.devices.some((d) => d.id === id)) selected.delete(id);
    updateStatus();
    $("connection").textContent = "● 已连接";
    if (document.activeElement !== $("search") && $("popup").hidden) render();
    notice("");
  } catch (e) {
    notice(e.message);
    $("connection").textContent = "连接中断";
  }
}
function modal(html, wide = false) {
  let body = $("dialogContent"),
    foot = $("dialogFooter");
  body.innerHTML = html;
  foot.replaceChildren();
  $("modal").classList.toggle("wide", wide);
  let title = body.querySelector("h2");
  $("dialogTitle").textContent = title?.textContent || "详情";
  title?.remove();
  let save = body.querySelector("#save");
  if (save) {
    let cancel = document.createElement("button");
    cancel.textContent = "取消";
    cancel.onclick = () => $("modal").close();
    foot.append(cancel, save);
    if (
      body.lastElementChild?.tagName === "P" &&
      !body.lastElementChild.textContent.trim()
    )
      body.lastElementChild.remove();
  }
  foot.hidden = !foot.children.length;
  if (!$("modal").open) $("modal").showModal();
}
async function action(path, data) {
  try {
    let result = await api(path, data);
    $("modal").close();
    await refresh();
    if (result.warning) notice(result.warning);
  } catch (e) {
    notice(e.message);
    alert(e.message);
  }
}
const metric = (name, value) =>
  '<div class="card"><small>' +
  name +
  '</small><div class="metric">' +
  value +
  "</div></div>";
function table(cols, rows) {
  return (
    '<div class="tablewrap"><table><thead><tr>' +
    cols.map((c) => "<th>" + c + "</th>").join("") +
    "</tr></thead><tbody>" +
    rows.join("") +
    "</tbody></table></div>"
  );
}
const tr = (c) =>
  "<tr>" + c.map((x) => "<td>" + x + "</td>").join("") + "</tr>";
function render() {
  if (!state.devices) return;
  $("title").textContent = titles[page];
  document
    .querySelectorAll("nav button")
    .forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  if (page === "catalog" || page === "kernel" || page === "builds")
    return extensionPage(page);
  if (["storage", "tasks"].includes(page)) return safe(monitor)(page);
  let h = "";
  if (page === "devices") {
    let ds = state.devices.filter((d) =>
      (d.ip + " " + d.serial + " " + d.inventory)
        .toLowerCase()
        .includes(search.toLowerCase()),
    );
    h =
      '<div class="cards">' +
      metric("已识别设备", state.devices.length) +
      metric("在线设备", state.devices.filter((d) => online(d)).length) +
      metric("镜像版本", state.images.length) +
      metric(
        "待执行任务",
        state.jobs.filter((j) => j.status === "queued").length,
      ) +
      '</div><div class="panel"><div class="toolbar"><input id="search" placeholder="搜索 IP / SN / 型号" value="' +
      esc(search) +
      '"><button id="all">全选当前</button><button id="none">清空选择</button><button data-rescan>重新扫描</button><button data-report>导出硬件</button><button data-baselines>BIOS 基线</button><button data-compare>多机对比</button><button data-assign>指定镜像</button><button id="dispatch" class="primary">下发任务（' +
      selected.size +
      "）</button></div>" +
      table(
        [
          "选择",
          "状态",
          "最近心跳",
          "IP 地址",
          "整机 SN",
          "适配机型",
          "当前镜像",
          "下次启动",
          "完整扫描",
          "硬盘",
          "操作",
        ],
        ds.map((d) => {
          let i = obj(d.inventory);
          return tr([
            '<input type="checkbox" data-check="' +
              d.id +
              '" ' +
              (selected.has(d.id) ? "checked" : "") +
              ">",
            badge(d),
            '<span data-age="' + d.id + '">' + elapsed(d) + "</span>",
            esc(d.ip),
            esc(d.serial),
            typeof modelTagHtml === "function" ? modelTagHtml(i) : esc(i.model),
            esc(i.image),
            esc(
              state.bindings?.find((r) => r.owner === d.id)?.version ||
                "跟随默认",
            ),
            scanLabel(d, i),
            (i.disks?.blockdevices || []).filter((x) => x.type === "disk")
              .length,
            '<button data-detail="' +
              d.id +
              '">硬件详情</button><button data-ssh="' +
              d.id +
              '">SSH</button><button class="danger" data-offline="' +
              d.id +
              '" ' +
              (health(d) === "离线" ? "" : "hidden") +
              ">删除</button>",
          ]);
        }),
      ) +
      (!ds.length
        ? '<div class="empty">暂无设备，等待 PXE Client 注册。</div>'
        : "") +
      "</div>";
  }
  if (page === "images" && diskTab) {
    $("content").innerHTML=imageTabs()+'<div id="diskList"></div>';
    return safe(diskList)()
  }
  if (page === "images") {
    h = imageTabs()+
      '<div class="cards">' +
      ["amd64", "arm64"]
        .map((a) =>
          metric(
            a + " 当前下发",
            esc(state.routes.find((r) => r.arch === a)?.version || "未设置"),
          ),
        )
        .join("") +
      '</div><div class="panel"><div class="toolbar"><button class="primary" id="build">＋ 构建版本</button><button id="import">导入已有版本</button><button id="pkgManage">软件包管理</button></div>' +
      table(
        ["架构", "版本", "内核", "状态", "创建时间", "操作"],
        state.images.map((i) => {
          let active = state.routes.some(
            (r) => r.arch === i.arch && r.version === i.version,
          );
          return tr([
            esc(i.arch),
            "<strong>" +
              esc(i.version) +
              "</strong>",
            i.kernel_id ? "K" + i.kernel_id : "默认 / 外部",
            status(
              {
                queued: "等待",
                blocked: "依赖失败",
                building: "构建中",
                canceled: "已撤回",
              }[i.status] || i.status,
            ) + (active ? ' <span class="pill good">下发中</span>' : ""),
            date(i.created),
            '<div class="row-actions"><button data-packages="' +
              i.id +
              '" ' +
              (i.status === "ready" ? "" : "disabled") +
              '>软件包 / 驱动</button><button data-log="' +
              i.id +
              '">日志</button>' +
              (active
                ? '<button data-deactivate="' + i.id + '">停用</button>'
                : i.status === "ready"
                  ? '<button data-activate="' + i.id + '">启用</button>'
                  : "") +
              '<button class="danger" data-delete="' +
              i.id +
              '" ' +
              (active ||
              ["building", "queued"].includes(i.status)
                ? 'disabled title="请先停用版本或等待构建结束"'
                : "") +
              ">删除</button></div>",
          ]);
        }),
      ) +
      "</div>";
  }
  if (page === "scripts" && libraryTab==="files") {
    if($("library"))return;
    $("content").innerHTML='<div id="library"></div>';
    return safe(library)();
  }
  if (page === "scripts") {
    h =
      '<div class="panel"><div class="toolbar"><button class="primary" id="newScript">＋ 新建脚本</button><button id="filesTab">返回文件库</button></div>' +
      table(
        ["名称", "超时", "命令预览", "操作"],
        state.scripts.map((s) =>
          tr([
            esc(s.name),
            s.timeout + " 秒",
            esc(s.body.slice(0, 70)),
            '<button data-script="' +
              s.id +
              '">编辑</button>' +
              '<button data-standalone="'+s.id+'">存为文件</button> '+
              removeButton("scripts", s),
          ]),
        ),
      ) +
      "</div>";
  }
  if (page === "workflows") {
    h =
      '<div class="panel"><div class="toolbar"><button class="primary" id="newWorkflow">＋ 新建功能</button></div>' +
      table(
        ["名称", "执行顺序", "操作"],
        state.workflows.map((w) =>
          tr([
            esc(w.name),
            obj(w.steps)
              .map((id) =>
                esc(state.scripts.find((s) => s.id === id)?.name || id),
              )
              .join(" → "),
            '<button data-workflow="' +
              w.id +
              '">编辑</button>' +
              removeButton("workflows", w),
          ]),
        ),
      ) +
      "</div>";
  }
  if (page === "jobs") {
    h =
      '<div class="panel">' +
      table(
        ["任务", "设备", "状态", "创建时间", "操作"],
        state.jobs.map((j) =>
          tr([
            esc(j.name),
            esc(state.devices.find((d) => d.id === j.device)?.ip || j.device),
            status(j.status),
            date(j.created),
            '<button data-job="' +
              j.id +
              '">查看结果</button>' +
              removeButton("jobs", j),
          ]),
        ),
      ) +
      "</div>";
  }
  let old = $("content").querySelector(".tablewrap");
  let pos = [old?.scrollLeft || 0, old?.scrollTop || 0];
  $("content").innerHTML = h;
  let wrap = $("content").querySelector(".tablewrap");
  if (wrap) wrap.scrollTo(...pos);
  bindRows();
  if ($("search")) {
    $("search").oninput = (e) => {
      search = e.target.value;
      let pos = e.target.selectionStart;
      render();
      $("search").focus();
      $("search").setSelectionRange(pos, pos);
    };
    $("all").onclick = () => {
      document
        .querySelectorAll("[data-check]")
        .forEach((c) => selected.add(c.dataset.check));
      render();
    };
    $("none").onclick = () => {
      selected.clear();
      render();
    };
    $("dispatch").onclick = () => dispatch();
  }
  document.querySelectorAll("[data-check]").forEach(
    (c) =>
      (c.onchange = () => {
        c.checked
          ? selected.add(c.dataset.check)
          : selected.delete(c.dataset.check);
        $("dispatch").textContent = "下发任务（" + selected.size + "）";
      }),
  );
  const bind = (sel, fn) =>
    document
      .querySelectorAll("[data-" + sel + "]")
      .forEach((b) => (b.onclick = () => fn(b.getAttribute("data-" + sel))));
  bind("remove-row", removeRow);
  document
    .querySelectorAll("[data-offline]")
    .forEach(
      (b) => (b.onclick = () => removeRow("devices:" + b.dataset.offline)),
    );
  bind("packages", (id) => imagePackages(state.images.find((x) => x.id == id)));
  bind("delete", (id) => {
    let i = state.images.find((x) => x.id == id);
    modal(
      "<h2>删除镜像版本</h2><p>将永久删除 " +
        esc(i.arch) +
        " / " +
        esc(i.version) +
        ' 的已发布镜像文件及版本记录。构建日志保留。</p><label>输入版本号确认</label><input id="confirmVersion" autocomplete="off"><button class="danger" id="save">永久删除</button>',
    );
    $("save").onclick = () =>
      action("delete-image", {
        arch: i.arch,
        version: i.version,
        confirm: $("confirmVersion").value,
      });
  });
  bind("deactivate", (id) => {
    let i = state.images.find((x) => x.id == id);
    if (confirm("停用后该架构将无法 PXE 启动，确定停用？"))
      action("deactivate", i);
  });
  bind("detail", (id) => detail(state.devices.find((d) => d.id === id)));
  bind("ssh", ssh);
  bind("log", async (id) => {
    try {
      modal(
        "<h2>构建日志</h2><pre>" +
          esc((await api("log?id=" + id)).log) +
          "</pre>",
      );
    } catch (e) {
      notice(e.message);
    }
  });
  bind("activate", (id) => {
    let i = state.images.find((i) => i.id == id);
    if (confirm("切换 " + i.arch + " 默认下发版本至 " + i.version + "？"))
      action("activate", i);
  });
  bind("script", (id) => script(state.scripts.find((s) => s.id == id)));
  bind("workflow", (id) => workflow(state.workflows.find((w) => w.id == id)));
  bind("job", (id) => {
    let j = state.jobs.find((j) => j.id == id);
    modal(
      "<h2>" +
        esc(j.name) +
        "</h2>" +
        status(j.status) +
        obj(j.results)
          .map(
            (r) =>
              "<h3>步骤 " +
              (r.index + 1) +
              " / exit " +
              r.rc +
              "</h3><pre>" +
              esc(r.output) +
              "</pre>",
          )
          .join(""),
    );
  });
  if ($("pkgManage")) $("pkgManage").onclick = () => gotoPage("catalog");
  if ($("build")) {
    $("build").onclick = () => image(false);
    $("import").onclick = () => image(true);
  }
  document.querySelectorAll("[data-standalone]").forEach(b=>b.onclick=safe(async()=>{
    const item=state.scripts.find(v=>v.id==b.dataset.standalone);
    const path=prompt("保存脚本副本 · 文件库相对路径","scripts/"+item.name+".sh");
    if(!path)return;
    const r=await fetch("/api/"+fileURL("put",path),{method:"POST",headers:{"X-PXE-Console":"web"},body:item.body});
    if(!r.ok)throw Error((await r.json()).error);
    libraryTab="files";folder=path.split("/").slice(0,-1).join("/");render()
  }));
  if ($("filesTab")) $("filesTab").onclick=()=>{libraryTab="files";render()};
  if ($("newScript")) $("newScript").onclick = () => script();
  if ($("newWorkflow")) $("newWorkflow").onclick = () => workflow();
}
async function imagePackages(i) {
  try {
    let p = await api(
      "image-packages?arch=" +
        encodeURIComponent(i.arch) +
        "&version=" +
        encodeURIComponent(i.version),
    );
    modal(
      "<h2>软件包 · " +
        esc(i.version) +
        " / " +
        esc(i.arch) +
        "</h2><p>" +
        (p.legacy
          ? "旧版或导入镜像：历史默认工具清单未保存，以下完整列表来自镜像实际安装记录。"
          : "已从最终镜像验证的软件包，按构建时的软件来源显示。") +
        '</p><div class="cards">' +
        metric("实际安装总数", p.installed.length) +
        metric("已识别指定包", p.requested.length) +
        "</div>"+supportTools(p)+'<button id="inspectSupport">检查镜像驱动</button><div id="supportRows"></div><h3>指定安装的软件包</h3>' +
        table(
          ["来源", "软件包", "版本", "架构"],
          p.requested.map((x) =>
            tr([esc(x.source), esc(x.name), esc(x.version), esc(x.arch)]),
          ),
        ) +
        (p.missing.length
          ? '<p class="hw-muted">未安装：' + esc(p.missing.join(", ")) + "</p>"
          : "") +
        "<details><summary>完整 Debian 软件包（含依赖）</summary>" +
        table(
          ["软件包", "版本", "架构"],
          p.installed.map((x) =>
            tr([esc(x.name), esc(x.version), esc(x.arch)]),
          ),
        ) +
        '</details><div class="toolbar"><button id="packageExport">导出软件包 JSON</button></div>',
      true,
    );
    $("inspectSupport").onclick=async()=>{
      const box=$("supportRows"),btn=$("inspectSupport");
      btn.disabled=true;box.textContent="读取启动镜像和根文件系统…";
      try {
        const r=await api("image-support?arch="+encodeURIComponent(i.arch)+"&version="+encodeURIComponent(i.version));
        box.innerHTML="<p>"+esc(r.release)+" · 表中仅列常见驱动，文件存在不保证设备已绑定。</p>"+
          table(["硬件","模块","配置项","检测位置","说明"],r.rows.map(row=>tr(row.map(esc))));
      } catch(e){box.textContent=e.message;} finally{btn.disabled=false;}
    };
    $("packageExport").onclick = () =>
      downloadFile(
        "packages-" + i.arch + "-" + i.version + ".json",
        JSON.stringify(p, null, 2),
        "application/json",
      );
  } catch (e) {
    notice(e.message);
    alert(e.message);
  }
}
function script(s = {}) {
  modal(
    '<h2>脚本定义</h2><label>名称</label><input id="name" value="' +
      esc(s.name) +
      '"><label>超时（秒）</label><input id="timeout" type="number" min="1" max="3600" value="' +
      (s.timeout || 60) +
      '"><label>Bash 脚本（以 root 执行）</label><textarea id="body" rows="10">' +
      esc(s.body) +
      '</textarea><button class="primary" id="save">保存脚本</button>',
  );
  $("save").onclick = () =>
    action("script", {
      id: s.id,
      name: $("name").value,
      timeout: $("timeout").value,
      body: $("body").value,
    });
}
function workflow(w = {}) {
  let steps = w.steps ? obj(w.steps) : [];
  modal(
    '<h2>功能编排</h2><label>功能名称</label><input id="name" value="' +
      esc(w.name) +
      '"><div id="steps"></div><button id="add">＋ 添加脚本</button> <button class="primary" id="save">保存功能</button>',
  );
  function draw() {
    $("steps").innerHTML = steps
      .map(
        (s, i) =>
          '<div class="step"><span>' +
          (i + 1) +
          '</span><select data-step="' +
          i +
          '">' +
          state.scripts
            .map(
              (x) =>
                '<option value="' +
                x.id +
                '" ' +
                (x.id == s ? "selected" : "") +
                ">" +
                esc(x.name) +
                "</option>",
            )
            .join("") +
          '</select><button data-up="' +
          i +
          '">↑</button><button data-remove="' +
          i +
          '">×</button></div>',
      )
      .join("");
    document
      .querySelectorAll("[data-step]")
      .forEach((x) => (x.onchange = () => (steps[+x.dataset.step] = +x.value)));
    document.querySelectorAll("[data-up]").forEach(
      (x) =>
        (x.onclick = () => {
          let i = +x.dataset.up;
          if (i > 0) [steps[i - 1], steps[i]] = [steps[i], steps[i - 1]];
          draw();
        }),
    );
    document.querySelectorAll("[data-remove]").forEach(
      (x) =>
        (x.onclick = () => {
          steps.splice(+x.dataset.remove, 1);
          draw();
        }),
    );
  }
  draw();
  $("add").onclick = () => {
    if (state.scripts.length) {
      steps.push(state.scripts[0].id);
      draw();
    } else alert("请先创建脚本");
  };
  $("save").onclick = () =>
    action("workflow", { id: w.id, name: $("name").value, steps });
}
function dispatch(ids = [...selected]) {
  if (!ids.length) return notice("请先选择设备");
  const targets = ids.map((id) => state.devices.find((d) => d.id === id));
  if (targets.some((d) => !d)) return notice("设备列表已变化，请重新选择");
  const choices = [...sessions].filter(
    (s) =>
      ids.length === 1 &&
      s.id === ids[0] &&
      !s.outputOnly &&
      !s.watching &&
      s.status === "已连接",
  );
  const opts = (rows, kind) =>
    rows
      .map(
        (row) =>
          '<option value="' +
          kind +
          ":" +
          row.id +
          '">' +
          esc(row.name) +
          "</option>",
      )
      .join("");
  modal(
    "<h2>下发脚本或功能 · " +
      ids.length +
      ' 台设备</h2><div class="targets">' +
      targets
        .map((d) => esc(d.ip) + " / " + esc(d.serial) + " · " + health(d))
        .join("<br>") +
      '</div><label>执行内容</label><select id="wf"><optgroup label="功能编排">' +
      opts(state.workflows, "workflow") +
      '</optgroup><optgroup label="单个脚本">' +
      opts(state.scripts, "script") +
      '</optgroup></select><label>关联终端</label><select id="watch"><option value="">不关联，仅保存执行记录</option><option value="new">新建输出终端（每台设备一个）</option>' +
      choices
        .map(
          (s, i) =>
            '<option value="' + i + '">已有 SSH · ' + esc(s.name) + "</option>",
        )
        .join("") +
      '</select><p>任务以 root 运行，离线设备上线后领取。关联后可查看只读输出，关闭终端不会取消任务。</p><button id="save" class="primary">确认下发</button>',
  );
  if (!$("wf").value) {
    $("save").disabled = true;
    $("wf").add(new Option("请先创建脚本或功能", ""));
  }
  $("save").onclick = async () => {
    const [kind, id] = $("wf").value.split(":"),
      watch = $("watch").value;
    const session = watch && watch !== "new" ? choices[Number(watch)] : null;
    if (session && (!sessions.has(session) || session.watching))
      return alert("终端不可用，请重新选择");
    if (
      !confirm(
        "确定向 " +
          ids.length +
          " 台设备下发「" +
          $("wf").selectedOptions[0].text +
          "」？",
      )
    )
      return;
    const btn = $("save");
    btn.disabled = true;
    try {
      const reply = await api("dispatch", {
        [kind]: id,
        devices: ids,
        watch: !!watch,
      });
      $("modal").close();
      if (watch) for (const j of reply.jobs) watchJob(j, session);
      await refresh();
    } catch (e) {
      alert(e.message);
      btn.disabled = false;
    }
  };
}
function removeButton(table, row) {
  return (
    '<button class="danger" data-remove-row="' +
    table +
    ":" +
    row.id +
    '" ' +
    (table === "jobs" && row.status === "running"
      ? 'disabled title="运行中不可删除"'
      : "") +
    ">" +
    (table === "jobs" && row.status === "queued" ? "取消并删除" : "删除") +
    "</button>"
  );
}
async function removeRow(value) {
  const [table, id] = value.split(":"),
    row = state[table].find((x) => x.id == id);
  if (!row) return;
  const target = table === "devices" ? row.ip + " / " + row.serial : row.name;
  const msg = {
    devices: "删除离线设备，保留历史执行记录。再次签到会重新注册。",
    jobs:
      row.status === "queued"
        ? "取消排队并删除此任务。"
        : "永久删除本次执行记录和输出。",
    scripts: "删除此脚本。",
    workflows: "删除此功能，保留脚本及已下发的任务。",
  };
  if (
    !confirm(
      msg[table] +
        "\n" +
        target +
        (table === "jobs" ? " #" + row.id + " · " + date(row.created) : "") +
        "\n确定继续？",
    )
  )
    return;
  await action("remove", {
    table,
    id,
    name: row.name,
    status: row.status,
    seen: row.seen,
    created: row.created,
  });
}
const clean = (v) =>
  v === null || v === undefined || v === "" ? "—" : String(v);
const arr = (v) => (Array.isArray(v) ? v : []);
const commandText = (v) => (typeof v === "string" ? v : v?.text || "");
function fields(text) {
  let out = {};
  for (let line of String(text).split(/\r?\n/)) {
    let m = line.match(/^\s*([^:]+):\s*(.*)$/);
    if (m) out[m[1].trim()] = m[2].trim();
  }
  return out;
}
function memoryModules(value) {
  return commandText(value)
    .split(/\n(?=Handle\s)/)
    .filter((x) => /\bMemory Device\s*\n/.test(x))
    .map(fields)
    .filter(
      (x) => x.Size && !/No Module Installed|Not Installed|^0\s/i.test(x.Size),
    );
}
function sizeText(n) {
  if (n === null || n === undefined || n === "" || !Number.isFinite(Number(n)))
    return "—";
  let v = Number(n);
  return v >= 1e12
    ? (v / 1e12).toFixed(2) + " TB"
    : v >= 1e9
      ? (v / 1e9).toFixed(2) + " GB"
      : (v / 1e6).toFixed(1) + " MB";
}
function inventoryGroups(d) {
  let i = obj(d.inventory),
    cpu = fields(commandText(i.cpu)),
    mem = memoryModules(i.memory),
    disks = arr(i.disks?.blockdevices).filter((x) => x.type === "disk"),
    nics = arr(i.network),
    addresses = arr(i.addresses);
  let groups = [
    {
      name: "整机",
      columns: ["项目", "值"],
      rows: [
        ["IP", d.ip],
        ["整机 SN", d.serial],
        ["厂商", i.vendor],
        ["型号", i.model],
        ["主机名", i.hostname],
        ["架构", i.arch],
        ["系统 UUID", i.uuid],
        ["主板 SN", i.board_serial],
        ["镜像版本", i.image],
        ["BIOS 版本", i.bios_version],
        ["最近签到", date(d.seen)],
      ],
    },
    {
      name: "CPU",
      columns: ["项目", "值"],
      rows: [
        ["型号", cpu["Model name"] || cpu["Architecture"]],
        ["逻辑 CPU", cpu["CPU(s)"]],
        ["插槽数", cpu["Socket(s)"]],
        ["每插槽核心", cpu["Core(s) per socket"]],
        ["每核心线程", cpu["Thread(s) per core"]],
        ["架构", cpu.Architecture || i.arch],
      ],
    },
    {
      name: "磁盘",
      columns: [
        "设备",
        "型号",
        "序列号",
        "固件",
        "容量",
        "接口",
        "HCTL",
        "WWN",
        "SMART",
      ],
      rows: disks.map((x) => {
        let smart = i.smart?.[x.path || "/dev/" + x.name] || {};
        return [
          x.path || "/dev/" + x.name,
          x.model,
          x.serial || smart.serial_number,
          x.rev || smart.firmware_version,
          sizeText(x.size),
          x.tran,
          x.hctl,
          x.wwn,
          typeof smart.smart_status?.passed === "boolean"
            ? smart.smart_status.passed
              ? "通过"
              : "异常"
            : "未读取",
        ];
      }),
    },
    {
      name: "内存",
      columns: [
        "插槽",
        "容量",
        "类型",
        "速率",
        "厂商",
        "序列号",
        "料号",
        "Rank",
        "额定速率",
        "数据位宽",
        "总位宽",
      ],
      rows: mem.map((x) => [
        x.Locator,
        x.Size,
        x.Type,
        x["Configured Memory Speed"] || x.Speed,
        x.Manufacturer,
        x["Serial Number"],
        x["Part Number"],
        x.Rank,
        x.Speed,
        x["Data Width"],
        x["Total Width"],
      ]),
    },
    {
      name: "网卡",
      columns: [
        "接口",
        "MAC",
        "状态",
        "速率",
        "IP",
        "驱动",
        "固件",
        "PCI 地址",
        "驱动版本",
        "双工",
        "MTU",
        "永久地址",
      ],
      rows: nics.map((n) => {
        let f = fields(commandText(n.driver_firmware)),
          ips = arr(addresses.find((a) => a.ifname === n.name)?.addr_info)
            .map((a) => a.local + "/" + a.prefixlen)
            .join(", ");
        return [
          n.name,
          n.mac,
          n.state,
          Number(n.speed) > 0 ? n.speed + " Mb/s" : "—",
          ips,
          f.driver,
          f["firmware-version"],
          f["bus-info"],
          f.version,
          i.links?.[n.name]?.duplex,
          i.links?.[n.name]?.mtu,
          commandText(i.links?.[n.name]?.permanent)
            .replace(/^Permanent address: /, "")
            .trim(),
        ];
      }),
    },
    {
      name: "BIOS 参数",
      columns: ["参数", "值"],
      rows: Object.entries(i.bios_params || {}).map(([k, v]) => [
        k.split("/").pop(),
        v,
      ]),
    },
    {
      name: "BMC",
      columns: ["项目", "值"],
      rows: Object.entries(fields(commandText(i.bmc))),
    },
  ];
  if (typeof extraGroups !== "function")
    for (let [tool, r] of Object.entries(i.raid || {})) {
      let data;
      try {
        data = JSON.parse(commandText(r));
      } catch {
        data = null;
      }
      let rows = [];
      function walk(v, path) {
        if (v === null || typeof v !== "object") {
          rows.push([path, v]);
          return;
        }
        for (let [k, x] of Object.entries(v))
          walk(x, path ? path + " / " + k : k);
      }
      if (data) walk(data, "");
      else rows = Object.entries(fields(commandText(r)));
      groups.push({ name: "RAID · " + tool, columns: ["参数", "值"], rows });
    }
  if (typeof extraGroups === "function") groups.push(...extraGroups(i));
  return groups;
}
function downloadFile(name, content, type) {
  let url = URL.createObjectURL(new Blob([content], { type })),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function csvCell(v) {
  let s = clean(v);
  if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
  return '"' + s.replace(/"/g, '""') + '"';
}
function exportInventory(d, format) {
  let i = obj(d.inventory),
    groups = inventoryGroups(d),
    name =
      "hardware-" +
      d.ip.replace(/[^a-zA-Z0-9.-]/g, "_") +
      "-" +
      new Date().toISOString().slice(0, 10);
  if (format === "json")
    return downloadFile(
      name + ".json",
      JSON.stringify(
        { ip: d.ip, serial: d.serial, seen: d.seen, groups, raw: i },
        null,
        2,
      ),
      "application/json",
    );
  let lines = [];
  for (let g of groups) {
    lines.push([g.name, ...g.columns].map(csvCell).join(","));
    for (let r of g.rows) lines.push(["", ...r].map(csvCell).join(","));
    lines.push("");
  }
  downloadFile(
    name + ".csv",
    "\uFEFF" + lines.join("\r\n"),
    "text/csv;charset=utf-8",
  );
}
function displayHardware(d, active = "overview") {
  let i = obj(d.inventory),
    groups = inventoryGroups(d),
    mem = groups.find((g) => g.name === "内存"),
    disk = groups.find((g) => g.name === "磁盘"),
    nic = groups.find((g) => g.name === "网卡");
  modal(
    "<h2>硬件配置 · " +
      esc(d.ip) +
      '</h2><div class="hw-head"><div><div class="hw-summary">' +
      esc(clean(i.vendor)) +
      " · " +
      esc(clean(i.model)) +
      "</div><p>SN: " +
      esc(d.serial) +
      "</p>" +
      badge(d) +
      '<span id="scanStamp">' +
      scanLabel(d, i) +
      "</span>" +
      '</div><div class="hw-export"><button id="rescanOne">重新扫描</button><button id="reloadOne">刷新详情</button><button class="primary" id="reportOne">导出硬件</button></div></div><div class="cards">' +
      metric(
        "磁盘（OS 可见）",
        Array.isArray(i.disks?.blockdevices) ? disk.rows.length : "—",
      ) +
      metric("内存条（已识别）", mem.rows.length || "—") +
      metric("网卡（已识别）", nic.rows.length || "—") +
      '</div><div class="hw-tabs" role="tablist"><button data-hwtab="overview" class="active">概览</button><button data-hwtab="disk">磁盘</button><button data-hwtab="memory">内存</button><button data-hwtab="net">网卡</button><button data-hwtab="firmware">BIOS / BMC</button><button data-hwtab="raid">RAID</button><button data-hwtab="pci">PCIe / 驱动</button><button data-hwtab="fw">固件汇总</button><button data-hwtab="diag">采集诊断</button><button data-hwtab="raw">原始数据</button></div><div id="hwBody"></div>',
    true,
  );
  const section = (g) =>
    '<section class="hw-section"><h3>' +
    esc(g.name) +
    "</h3>" +
    (g.rows.length
      ? g.columns.length === 2
        ? '<div class="hw-kv">' +
          g.rows
            .map(
              (r) =>
                "<div><small>" +
                esc(clean(r[0])) +
                "</small><strong>" +
                esc(clean(r[1])) +
                "</strong></div>",
            )
            .join("") +
          "</div>"
        : table(
            g.columns,
            g.rows.map((r) => tr(r.map((x) => esc(clean(x))))),
          )
      : '<p class="hw-muted">未采集到数据，可能由硬件或工具不支持导致。</p>') +
    "</section>";
  function show(t) {
    let names = {
      overview: ["整机", "运行环境", "CPU", "处理器插槽"],
      disk: ["磁盘", "健康与扇区", "NVMe 控制器", "命名空间"],
      memory: ["内存", "内存阵列"],
      net: ["网卡","网卡工具","网卡厂商参数","网卡查询输出"],
      firmware: ["本地固件","带内采集诊断","固件属性","Linux 实际状态", "SCELNX", "UEFI 启动项", "BIOS 参数", "BMC", "BMC 网络", "FRU", "传感器", "电源"],
      pci: ["PCIe", "内核模块"],
      fw: ["固件汇总"],
      diag: ["采集诊断","带内采集诊断","网卡工具"],
    };
    let html =
      t === "raw"
        ? '<section class="hw-section"><h3>原始采集记录</h3>' +
          Object.entries(i)
            .map(
              ([k, v]) =>
                "<details><summary>" +
                esc(k) +
                "</summary><pre>" +
                esc(typeof v === "string" ? v : JSON.stringify(v, null, 2)) +
                "</pre></details>",
            )
            .join("") +
          "</section>"
        : t === "raid"
          ? groups
              .filter(
                (g) =>
                  g.name.startsWith("RAID") && !g.name.startsWith("RAID ·"),
              )
              .map(section)
              .join("") ||
            '<p class="hw-muted">没有 RAID 厂商工具采集结果。硬件 RAID 的物理盘可能不会出现在 OS 磁盘列表。</p>'
          : groups
              .filter((g) => names[t]?.includes(g.name))
              .map(section)
              .join("");
    if (t === "firmware") {
      html = groups.filter(g => names.firmware.includes(g.name) && g.rows.length)
        .sort((a,b)=>names.firmware.indexOf(a.name)-names.firmware.indexOf(b.name))
        .map(section).join("");
    }
    if (t === "raid") html = topology(i) + html;
    if (t === "disk")
      html +=
        '<p class="hw-muted">仅显示 TYPE=disk，排除 loop、光驱等；硬件 RAID 下可能为逻辑盘。物理盘信息请查看 RAID 页。</p>';
    if (t === "raid" && groups.some((g) => g.name.startsWith("RAID")))
      html +=
        '<p class="hw-muted">完整厂商输出保留在原始数据和 JSON 导出中。</p>';
    $("hwBody").innerHTML = (t==="firmware"?'<div class="toolbar"><input id="biosFilter" placeholder="筛选 BIOS 参数、值或来源"><span>Linux 实际状态仅反映当前系统</span></div>':"")+html;
    if(t==="firmware") $("biosFilter").oninput=e=>{
      const key=e.target.value.trim().toLowerCase();
      $("hwBody").querySelectorAll("section").forEach(s=>{
        const items=[...s.querySelectorAll("tbody tr,.hw-kv > div")];
        items.forEach(r=>r.hidden=!(s.querySelector("h3").textContent+" "+r.textContent).toLowerCase().includes(key));
        s.hidden=!!key&&items.every(r=>r.hidden)
      });
    };


    document.querySelectorAll("[data-hwtab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.hwtab === t);
      b.setAttribute("aria-selected", String(b.dataset.hwtab === t));
    });
  }
  document
    .querySelectorAll("[data-hwtab]")
    .forEach((b) => (b.onclick = () => show(b.dataset.hwtab)));
  $("scanStamp").dataset.id = d.id;
  $("scanStamp").dataset.stamp = i.scan_received || "";
  $("reportOne").onclick = () => report([d]);
  $("reloadOne").onclick = () =>
    detail(d, document.querySelector("[data-hwtab].active")?.dataset.hwtab);
  $("rescanOne").onclick = safe(async () => {
    await requestScan([d.id]);
    $("scanStamp").textContent = "  已请求扫描，完成后刷新详情";
  });
  $("rescanOne").disabled =
    !["0.9", "0.10.0", "0.10.1", "0.11.2", "0.12.0", "0.16.0", "0.17.1", "0.17.2", "0.19.0"].includes(i.agent_version) ||
    ["pending", "running"].includes(d.scan_state);
  show(active);
}

function supportTools(p) {
  const tools={"pxe-wxtool":"网迅 · 网卡查询","pxe-scelnx":"AMI BIOS · Setup 参数",
    mft:"NVIDIA Mellanox · 固件及链路查询",storcli:"MegaRAID · 控制器及磁盘",
    storcli64:"MegaRAID · 控制器及磁盘",storcli2:"MegaRAID · 新版管理工具",
    perccli:"Dell PERC",ssacli:"HPE Smart Array",arcconf:"Microchip Adaptec"};
  const rows=p.installed.filter(x=>Object.hasOwn(tools,x.name)||p.local_packages?.includes(x.name));
  return "<h3>镜像内的硬件工具与本地包</h3>"+(rows.length?
    table(["适用硬件 / 用途","软件包","版本"],rows.map(x=>tr([esc(tools[x.name]||"其他本地包"),esc(x.name),esc(x.version)]))):
    "<p>未发现已知工具包。</p>");
}
