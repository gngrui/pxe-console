const workspaces = {};
const safe =
  (fn) =>
  async (...args) => {
    try {
      await fn(...args);
    } catch (err) {
      alert(err.message);
    }
  };
function clearExtensions() {
  for (const key of Object.keys(workspaces)) {
    workspaces[key].dispose?.();
    delete workspaces[key];
  }
}
function extensionPage(name) {
  let root = workspaces[name];
  if (root?.isConnected) return;
  if (!root) {
    root = workspaces[name] = document.createElement("section");
    root.className = "work";
    $("content").replaceChildren(root);
    root.ready = safe(
      { kernel: kernelPage, builds: buildPage, catalog: catalogPage }[name],
    )(root);
  } else {
    $("content").replaceChildren(root);
    root.load?.();
  }
}
const archSelect =
  '<select class="target"><option>amd64</option><option>arm64</option></select>';
async function catalogPage(root) {
  root.innerHTML =
    '<div class="toolbar">目标架构 ' +
    archSelect +
    '<button class="aptAdd">＋ 添加 APT 包</button><button class="upload">上传 DEB</button><input type="file" hidden accept=".deb"><button class="reload">刷新清单</button></div><div class="catalogList"></div>';
  const el = (q) => root.querySelector(q);
  const arch = () => el(".target").value;
  let generation = 0;
  const draw = safe(async () => {
    const ticket = ++generation,
      data = await api("package-config");
    if (ticket !== generation) return;
    const list = el(".catalogList"),
      a = arch();
    list.innerHTML =
      ["local", "apt"]
        .map((source) => {
          const local = source === "local";
          const items = data[source][a];
          return (
            "<h3>" +
            (local ? "本地 DEB" : "APT 软件源") +
            "　" +
            items.length +
            "</h3>" +
            table(
              ["软件包", "目标架构", "版本", "安装策略", "操作"],
              items.map((r, i) =>
                tr([
                  '<span title="' +
                    esc(r.depends || "") +
                    '">' +
                    esc(r.name) +
                    "</span>",
                  local ? (r.valid ? esc(r.arch)+" · ELF" : "—") : esc(a),
                  local ? esc(r.version || "无效文件") : "构建时解析",
                  r.required
                    ? "必需"
                    : r.valid === false
                      ? "不可用"
                      : '<label><input type="checkbox" data-pick="' +
                        source +
                        ":" +
                        i +
                        '" ' +
                        (r.default ? "checked" : "") +
                        "> 默认安装</label>",
                  r.required || (local && !r.uploaded)
                    ? "—"
                    : '<button class="danger" data-drop="' +
                      source +
                      ":" +
                      i +
                      '">删除</button>',
                ]),
              ),
            )
          );
        })
        .join("") +
      "<p>必需项由系统保留。默认安装可在单次构建中取消。APT 版本及依赖由目标系统在构建时解析。</p>";
    list.querySelectorAll("[data-pick],[data-drop]").forEach((ctrl) => {
      const [source, i] = (ctrl.dataset.pick || ctrl.dataset.drop).split(":"),
        name = data[source][a][i].name;
      ctrl[ctrl.dataset.drop ? "onclick" : "onchange"] = safe(async () => {
        if (
          ctrl.dataset.drop &&
          !confirm("从 " + a + " 删除 " + name + "？已发布镜像不变。")
        )
          return;
        ctrl.disabled = true;
        try {
          await api("catalog", {
            arch: a,
            op: source + (ctrl.dataset.drop ? "-remove" : "-set"),
            name,
            default: ctrl.checked,
          });
        } finally {
          await draw();
        }
      });
    });
  });
  el(".target").onchange = el(".reload").onclick = draw;
  el(".aptAdd").onclick = () => {
    const a = arch();
    modal(
      "<h2>添加 APT 软件包 · " +
        a +
        '</h2><label>用空格或换行分隔软件包名</label><textarea id="aptNames" placeholder="fio htop sysstat"></textarea><button id="save">添加</button>',
    );
    $("save").onclick = safe(async () => {
      const name = $("aptNames").value.trim();
      if (!name) throw Error("请输入包名");
      await api("catalog", { arch: a, op: "apt-add", name });
      $("modal").close();
      await draw();
    });
  };
  const file = el("input[type=file]");
  el(".upload").onclick = () => file.click();
  file.onchange = safe(async () => {
    const f = file.files[0],
      a = arch();
    file.value = "";
    if (
      !f ||
      !confirm(
        "上传至 " +
          a +
          "：" +
          f.name +
          "？仅使用可信 DEB，安装脚本可能以 root 运行。",
      )
    )
      return;
    if (f.size > 64 * 1024 * 1024) throw Error("文件超过 64 MiB");
    const response = await fetch("/api/upload-deb?arch=" + a, {
      method: "POST",
      headers: { "X-PXE-Console": "web" },
      body: f,
    });
    if (!response.ok) throw Error((await response.json()).error);
    await draw();
  });
  await draw();
}
async function image(importing, chosen = 0, parent = "") {
  let cfg, kernels;
  try {
    if (!importing)
      [cfg, kernels] = await Promise.all([
        api("package-config"),
        compilation("list"),
      ]);
  } catch (e) {
    return alert(e.message);
  }
  modal(
    "<h2>" +
      (importing ? "导入已有版本" : "构建镜像版本") +
      '</h2><div class="formRow">架构 ' +
      archSelect.replace('class="target"', 'id="arch"') +
      ' 版本号 <input id="ver" placeholder="例如 v0.6"></div>' +
      (importing
        ? "<p>请先将三件套放在对应架构的 versions/版本号/ 目录。</p>"
        : '<label>构建方式</label><select id="method"><option value="full">完整构建</option><option value="base">冻结基础镜像 · Debian 官方内核</option><option value="derived">增量构建 · 继承基础镜像</option></select><select id="parent" hidden></select><label>内核版本</label><select id="kversion"></select><div id="packageBlock"><h3>可选工具组</h3><div class="choices" id="toolGroups"></div><div class="toolbar" id="toolSummary"></div><div id="choices"></div><label>本次追加 APT 包（空格或换行分隔）</label><textarea id="packages" placeholder="fio htop sysstat"></textarea></div>' +
          routing()) +
      '<button class="primary" id="save">确认</button>',
    !importing,
  );
  function update() {
    const a = $("arch").value;
    $("kversion").innerHTML =
      '<option value="">Debian 默认内核</option>' +
      (a === "amd64"
        ? kernels.rows
            .filter((k) => k.status === "ready")
            .map(
              (k) =>
                '<option value="' +
                k.id +
                '" ' +
                (k.id === chosen ? "selected" : "") +
                ">K" +
                k.id +
                " · " +
                esc(k.name + " · " + k.release) +
                "</option>",
            )
            .join("")
        : "");
    $("choices").innerHTML = ["apt", "local"]
      .map(
        (source) =>
          "<h3>" +
          (source === "apt" ? "APT 软件源" : "本地 DEB") +
          '</h3><div class="choices">' +
          cfg[source][a]
            .map(
              (r) =>
                '<label><input type="checkbox" data-src="' +
                source +
                '" value="' +
                esc(r.name) +
                '" ' +
                (r.default ? "checked " : "") +
                (r.required || r.valid === false ? "disabled" : "") +
                "> " +
                esc(r.name) +
                (r.version ? " · " + esc(r.version) : "") +
                (r.required ? "（必需）" : "") +
                "</label>",
            )
            .join("") +
          "</div>",
      )
      .join("");
  }
  if (!importing) {
    $("parent").innerHTML = baseOptions();
    $("parent").value = parent || bases()[0]?.version || "";
    $("method").value = parent ? "derived" : "full";
    function mode() {
      const m = $("method").value;
      $("packageBlock").hidden = m === "derived";
      $("parent").hidden = m !== "derived";
      $("kversion").disabled = m === "base";
      if (m === "base") $("kversion").value = "";
    }
    $("toolGroups").innerHTML=Object.entries(cfg.groups).map(([name,pkgs])=>
      '<label title="'+esc(pkgs)+'"><input type="checkbox" value="'+esc(name)+'"> '+esc(name)+'</label>').join("");
    function syncGroups(){
      const pkgs=new Set([...$("toolGroups").querySelectorAll(":checked")].flatMap(e=>cfg.groups[e.value].split(" ")));
      $("choices").querySelectorAll('[data-src=apt]').forEach(e=>{
        if(pkgs.has(e.value)){
          if(!e.disabled){e.dataset.prev=e.checked?"1":"0";e.checked=true;e.disabled=true}
        }else if(e.dataset.prev!==undefined){
          e.checked=e.dataset.prev==="1";e.disabled=false;delete e.dataset.prev;
        }
      });
      $("toolSummary").textContent=pkgs.size?"工具组包含 "+pkgs.size+" 项 · "+[...pkgs].join(" "):"仅本次构建生效，悬停可查看包名";
    }
    $("toolGroups").onchange=syncGroups;
    syncGroups();
    $("method").onchange = mode;
    $("arch").onchange = () => {
      update();
      syncGroups();
      $("method").value = "full";
      mode();
    };
    mode();
    update();
    syncGroups();
    mode();
  }
  $("save").onclick = () => {
    const body = { arch: $("arch").value, version: $("ver").value.trim() };
    if (!importing) {
      for (const k of ["apt", "local"])
        body[k] = Array.from(
          document.querySelectorAll('[data-src="' + k + '"]:checked'),
          (x) => x.value,
        );
      body.groups=[...$("toolGroups").querySelectorAll(":checked")].map(e=>e.value);
      body.packages = $("packages").value;
      body.kernel_id = Number($("kversion").value) || null;
      Object.assign(body, targetPlan());
      body.base = $("method").value === "base";
      if ($("method").value === "derived") {
        body.parent = $("parent").value;
        if (!body.parent || !body.kernel_id)
          return alert("选择冻结基础镜像和自编内核");
      } else if (
        !body.apt.includes("openssh-server") &&
        !confirm("未选择 SSH 服务，网页终端可能不可用。继续？")
      )
        return;
    }
    action(importing ? "import" : "build", body);
  };
}
async function kernelPage(root) {
  const call = (op, data = {}) => api("kernel/" + op, data);
  let info,
    path = "",
    editor,
    head = "",
    saving = false,
    timer,
    disposed = false,
    expanded = new Set([""]),
    onlyChanged = false;
  const el = (q) => root.querySelector(q);
  const tabs = new Map(),
    dirty = () => [...tabs.values()].some((t) => t.dirty);
  const before = (e) => {
    if (dirty()) {
      e.preventDefault();
      e.returnValue = "";
    }
  };
  window.addEventListener("beforeunload", before);
  root.dispose = () => {
    disposed = true;
    clearTimeout(timer);
    window.removeEventListener("beforeunload", before);
    for (const t of tabs.values()) t.editor.destroy();
  };
  async function load() {
    info = await call("status");
    if (disposed) return;
    if (!info.ready) {
      root.innerHTML =
        '<div class="intro"><h3>导入 Debian 内核源码</h3><p>从 PXE 虚拟机的 /usr/src 读取源码归档，第一次导入会建立独立的 Git 基线。</p><p>剩余空间 ' +
        (info.free / 2 ** 30).toFixed(1) +
        " GiB</p><p>" +
        esc(info.message) +
        "</p>" +
        (info.archives.length
          ? "<select>" +
            info.archives
              .map((a) => "<option>" + esc(a) + "</option>")
              .join("") +
            '</select> <button class="load primary">导入并创建基线</button>'
          : "<p>请先在虚拟机安装与目标内核匹配的源码包，例如</p><pre>sudo apt-get update\nsudo apt-get install git linux-source-6.12</pre>") +
        ' <button class="reload">重新检测</button></div>';
      if (!info.running) {
        el(".intro").insertAdjacentHTML(
          "beforeend",
          '<h3>从虚拟机 APT 源下载</h3><p>先核对客户端内核版本。仅下载并导入源码，不会安装或切换内核。</p><button class="scan">查询可用版本</button><div class="download"></div>',
        );
        el(".scan").onclick = safe(async () => {
          const candidates = await call("candidates");
          el(".download").innerHTML = candidates.length
            ? "<select>" +
              candidates
                .map((n) => "<option>" + esc(n) + "</option>")
                .join("") +
              "</select> <button>下载并创建基线</button>"
            : "未找到候选包，请在虚拟机运行 sudo apt-get update 后重试。";
          if (candidates.length)
            el(".download button").onclick = safe(async () => {
              const pkg = el(".download select").value;
              if (!confirm("使用 " + pkg + " 作为唯一源码基线？")) return;
              await call("download", { package: pkg });
              await load();
            });
        });
      }
      el(".reload").onclick = safe(load);
      if (el(".load")) {
        el(".load").disabled = info.running;
        el(".load").onclick = safe(async () => {
          if (!confirm("仅初始化一次。确认以该归档为基线？")) return;
          el(".load").disabled = true;
          await call("import", { archive: el(".intro>select").value });
          await load();
        });
      }
      clearTimeout(timer);
      if (info.running) timer = setTimeout(safe(load), 1800);
      return;
    }
    root.innerHTML =
      '<div class="toolbar kernelbar"><strong></strong><button class="stageFile">暂存文件</button><button class="indexPanel"></button><button class="save primary">提交文件</button><button class="commit">多文件提交</button><button class="compile">编译</button><button class="find">查找</button><button class="go">跳行</button><button class="diff">与基线比较</button></div><div class="panes"><div class="explorer"><div class="lookup"><input placeholder="文件名或代码" value="sd.c"><button class="names">文件</button><button class="code">代码</button></div><div class="toolbar"><button class="tree">目录树</button><button class="gitTree">Git 树</button><button class="changed"></button></div><div class="toolbar"><button class="recent">最近与收藏</button><button class="symbols">符号</button><button class="star"></button></div><div class="files"></div></div><div class="source"><div class="docTabs"></div><div class="filename">选择左侧文件，或搜索 sd_probe</div><div class="cmHost"></div></div></div>';
    const recentKey = "pxe-recent",
      starKey = "pxe-stars";
    const items = (k) => JSON.parse(localStorage.getItem(k) || "[]");
    function title() {
      el(".filename").textContent = path
        ? path + (tabs.get(path)?.dirty ? "  ·  未提交" : "")
        : "从左侧打开源码文件";
      const pending = info.staged.length || info.unstaged.length;
      el(".indexPanel").textContent = "暂存区 (" + info.staged.length + ")";
      el(".indexPanel").disabled = saving;
      el(".stageFile").disabled =
        saving ||
        !path ||
        !(tabs.get(path)?.dirty || info.unstaged.includes(path));
      if (info.staged.includes(path))
        el(".filename").textContent += "  ·  已暂存";
      if (info.unstaged.includes(path))
        el(".filename").textContent += "  ·  工作区未暂存";
      el(".save").disabled = pending || !tabs.get(path)?.dirty || saving;
      el(".commit").disabled = pending || !dirty() || saving;
      el(".symbols").disabled =
        el(".star").disabled =
        el(".find").disabled =
        el(".go").disabled =
          !path;
      el(".star").textContent = items(starKey).includes(path)
        ? "★ 已收藏"
        : "☆ 收藏";
      for (const [name, t] of tabs) {
        t.tab.classList.toggle("chosen", name === path);
        t.tab.firstChild.textContent =
          (t.dirty ? "● " : "") + name.split("/").pop();
      }
    }
    function activate(name, line) {
      if (!tabs.has(name)) return;
      path = name;
      for (const [n, t] of tabs) t.host.hidden = n !== name;
      const t = tabs.get(name);
      editor = t.editor;
      t.tab.scrollIntoView({ block: "nearest", inline: "nearest" });
      title();
      if (line) editor.jump(line);
      else t.host.querySelector(".cm-content")?.focus({ preventScroll: true });
    }
    function closeTab(name, force = false) {
      const t = tabs.get(name);
      if (
        !t ||
        (!force &&
          (saving || (t.dirty && !confirm("放弃 " + name + " 的未提交修改？"))))
      )
        return;
      t.editor.destroy();
      t.host.remove();
      t.tab.remove();
      tabs.delete(name);
      if (path === name) {
        path = "";
        editor = null;
        if (tabs.size) activate([...tabs.keys()].at(-1));
        else head = "";
      }
      title();
    }
    async function open(name, line, historical) {
      if (tabs.has(name)) return activate(name, line);
      const data = await call("read", { path: name });
      if (disposed) return;
      if (tabs.has(name)) return activate(name, line);
      if (head && head !== data.head)
        throw Error("源码快照已更新，请备份修改后关闭旧标签再打开");
      head = data.head;
      const tab = document.createElement("div"),
        host = document.createElement("div");
      host.className = "docHost";
      tab.title = name;
      const exit = button("×", () => closeTab(name));
      exit.title = "关闭 " + name;
      tab.append(
        button("", () => activate(name)),
        exit,
      );
      el(".docTabs").append(tab);
      el(".cmHost").append(host);
      const t = { host, tab, base: data.text, disk: data.disk, dirty: false };
      tabs.set(name, t);
      t.editor = openCode(host, historical ?? data.text, () => {
        t.dirty = t.editor.value() !== t.base;
        title();
      });
      t.dirty = t.editor.value() !== t.base;
      localStorage[recentKey] = JSON.stringify(
        [name, ...items(recentKey).filter((v) => v !== name)].slice(0, 20),
      );
      activate(name, line);
    }
    el(".symbols").onclick = () => {
      ++epoch;
      const list = el(".files"),
        name = path;
      list.replaceChildren();
      const input = document.createElement("input");
      input.placeholder = "筛选函数与结构体";
      input.style.cssText = "margin:8px;width:calc(100% - 16px)";
      const hits = document.createElement("div");
      list.append(input, hits);
      const symbols = editor.symbols();
      input.oninput = () => {
        const matches = symbols.filter((x) =>
          x.name.toLowerCase().includes(input.value.toLowerCase()),
        );
        hits.textContent = matches.length ? "" : "未解析到匹配的符号";
        for (const x of matches)
          hits.append(
            button(x.name + " · " + x.line, () => open(name, x.line)),
          );
      };
      input.oninput();
      input.focus();
    };
    el(".star").onclick = () => {
      let list = items(starKey);
      localStorage[starKey] = JSON.stringify(
        list.includes(path) ? list.filter((n) => n !== path) : [path, ...list],
      );
      title();
    };
    el(".recent").onclick = () => {
      ++epoch;
      const list = el(".files");
      list.replaceChildren();
      for (const k of [starKey, recentKey]) {
        const h = document.createElement("h3");
        h.textContent = k === starKey ? "收藏" : "最近打开";
        list.append(h);
        for (const name of items(k))
          list.append(button(name, () => open(name)));
      }
    };
    function button(label, click, depth = 0) {
      const b = document.createElement("button");
      b.textContent = label;
      b.title = label;
      b.style.paddingLeft = 8 + depth * 15 + "px";
      b.onclick = safe(click);
      return b;
    }
    let epoch = 0;
    async function tree() {
      const seq = ++epoch,
        list = el(".files"),
        frag = document.createDocumentFragment();
      async function branch(parent, depth) {
        const rows = await call("tree", { path: parent });
        for (const item of rows) {
          const full = (parent ? parent + "/" : "") + item.name;
          const count = info.changed.filter((f) =>
            item.dir ? f.startsWith(full + "/") : f === full,
          ).length;
          if (onlyChanged && !count) continue;
          const unfolded = expanded.has(full) || onlyChanged;
          const label =
            (item.dir ? (unfolded ? "▾ " : "▸ ") : "   ") +
            item.name +
            (count ? (item.dir ? " (" + count + ")" : "  M") : "");
          const b = button(
            label,
            async () => {
              if (!item.dir) return open(full);
              if (onlyChanged) return;
              if (expanded.has(full)) expanded.delete(full);
              else expanded.add(full);
              await tree();
            },
            depth,
          );
          if (count) b.className = "modified";
          frag.append(b);
          if (item.dir && unfolded) await branch(full, depth + 1);
        }
      }
      await branch("", 0);
      if (epoch === seq) list.replaceChildren(frag);
    }
    async function search(code) {
      const seq = ++epoch,
        list = el(".files");
      list.textContent = "搜索中…";
      const rows = await call("find", {
        text: el(".lookup input").value,
        code,
      });
      if (seq !== epoch) return;
      list.textContent = rows.length ? "" : "无匹配结果";
      for (const r of rows)
        list.append(
          button(r.path + (r.line ? ":" + r.line + "  " + r.text : ""), () =>
            open(r.path, r.line),
          ),
        );
    }
    function sync() {
      el(".kernelbar strong").textContent =
        (info.branch || "分离 HEAD") + " · " + info.history[0][0].slice(0, 8);
      el(".kernelbar strong").title = info.base + " · " + info.history[0][0];
      el(".changed").textContent = "仅改动 (" + info.changed.length + ")";
      title();
    }
    function indexArgs() {
      return {
        head: head || info.history[0][0],
        branch: info.branch,
        indexKey: info.indexKey,
      };
    }
    async function stageAction(op, args) {
      if (saving) return;
      saving = true;
      title();
      try {
        const result = await call(op, { ...indexArgs(), ...args });
        if (disposed) return;
        if (op === "stage") {
          const t = tabs.get(args.path);
          t.disk = result.disk;
          t.base = args.text;
          t.dirty = t.editor.value() !== t.base;
        }
        if (op === "commit-index") head = result.head;
        info = await call("status");
        sync();
        if (op === "commit-index") {
          if (el(".gitGraph")) await showGraph();
          else await tree();
        }
      } finally {
        saving = false;
        if (!disposed) title();
      }
    }
    el(".stageFile").onclick = safe(async () => {
      const t = tabs.get(path);
      if (!t) return;
      await stageAction("stage", {
        path,
        text: t.editor.value(),
        disk: t.disk,
      });
    });
    async function stagePanel() {
      const patch = await call("index-diff", indexArgs());
      const row = (name, i, staged) =>
        '<div class="indexRow"><button data-edit="' +
        (staged ? "s" : "u") +
        i +
        '">' +
        esc(name) +
        "</button>" +
        (tabs.get(name)?.dirty ? " · 另有编辑" : "") +
        (staged ? '<button data-unstage="' + i + '">取消暂存</button>' : "") +
        "</div>";
      modal(
        "<h2>Git 暂存区 · " +
          esc(info.branch || "分离 HEAD") +
          "</h2>" +
          "<p>仅提交下列已暂存版本。取消暂存会保留工作区文件。</p>" +
          info.staged.map((n, i) => row(n, i, true)).join("") +
          (info.unstaged.length
            ? "<h3>工作区未暂存</h3>" +
              info.unstaged.map((n, i) => row(n, i, false)).join("")
            : "") +
          (info.staged.length
            ? '<pre class="indexPatch">' +
              esc(patch.text) +
              (patch.truncated ? "\n仅显示前 2 MiB" : "") +
              '</pre><label>提交说明</label><input maxlength="140" id="indexMessage"><button id="save" class="primary">提交暂存内容</button>'
            : "<p>暂无暂存内容。打开修改过的文件，点击「暂存文件」。</p>"),
        true,
      );
      for (const b of document.querySelectorAll(".indexRow [data-edit]")) {
        b.onclick = safe(async () => {
          const key = b.dataset.edit;
          $("modal").close();
          await open(
            (key[0] === "s" ? info.staged : info.unstaged)[
              Number(key.slice(1))
            ],
          );
        });
      }
      for (const b of document.querySelectorAll("[data-unstage]")) {
        b.onclick = safe(async () => {
          $("modal").close();
          await stageAction("unstage", {
            path: info.staged[b.dataset.unstage],
          });
          await stagePanel();
        });
      }
      if (info.staged.length)
        $("save").onclick = safe(async () => {
          const input = $("indexMessage");
          if (!input.value.trim()) return input.focus();
          $("modal").close();
          await stageAction("commit-index", { message: input.value.trim() });
        });
    }
    el(".indexPanel").onclick = safe(stagePanel);
    async function commit(names, message, compile = false) {
      if (saving || !names.length) return;
      if (info.staged.length || info.unstaged.length) return stagePanel();
      const files = names.map((n) => ({
        path: n,
        text: tabs.get(n).editor.value(),
      }));
      saving = true;
      title();
      try {
        if (!info.branch) {
          const name = prompt("当前为分离 HEAD，请为修改新建分支");
          if (!name) return;
          info.branch = (
            await call("ref", {
              action: "new",
              name,
              head,
              branch: "",
              rev: head,
            })
          ).branch;
          sync();
        }
        const result = await call("save-many", {
          files,
          message,
          head,
          branch: info.branch,
        });
        if (disposed) return;
        head = result.head;
        for (const f of files) {
          const t = tabs.get(f.path);
          t.disk = result.disks[f.path];
          t.base = f.text;
          t.dirty = t.editor.value() !== t.base;
        }
        info = await call("status");
        sync();
        if (el(".gitGraph")) await showGraph();
        else await tree();
        if (compile) {
          if (dirty())
            throw Error("已提交所选文件。请先处理其他未提交内容再编译");
          if (info.history[0][0] !== head)
            throw Error("快照已变化，请在编译页选择刚提交的版本");
          await compileForm(head);
        }
      } finally {
        saving = false;
        if (!disposed) title();
      }
    }
    const save = safe(async () => {
      if (!tabs.get(path)?.dirty) return;
      const message = prompt("提交说明", "修改 " + path);
      if (message !== null) await commit([path], message);
    });
    function selectCommit() {
      const names = [...tabs].filter(([, t]) => t.dirty).map(([n]) => n);
      if (!names.length || saving) return;
      modal(
        "<h2>提交源码快照</h2><p>所选文件将合并为一个 Git 提交。</p>" +
          names
            .map(
              (n, i) =>
                `<label class="pickFile"><input type="checkbox" data-pick="${i}" checked> ${esc(n)}</label>`,
            )
            .join("") +
          '<label>提交说明</label><input id="message8" maxlength="140"><label><input id="compile8" type="checkbox"> 提交后打开编译窗口</label><button class="primary" id="save">提交</button>',
      );
      $("save").onclick = safe(async () => {
        const chosen = [
          ...document.querySelectorAll("[data-pick]:checked"),
        ].map((b) => names[b.dataset.pick]);
        if (!chosen.length) throw Error("请至少选择一个文件");
        if ($("compile8").checked && chosen.length !== names.length)
          throw Error("编译前请选中全部修改");
        $("modal").close();
        await commit(chosen, $("message8").value, $("compile8").checked);
      });
    }
    root.addEventListener(
      "keydown",
      (e) => {
        if (!(e.ctrlKey || e.metaKey)) return;
        const key = e.key.toLowerCase();
        let run;
        if (key === "s") run = e.shiftKey ? selectCommit : save;
        if (key === "p" || (key === "f" && e.shiftKey))
          run = () => {
            el(".lookup input").focus();
            el(".lookup input").select();
            el(".lookup input").dataset.code = key === "f" ? "1" : "";
          };
        if (editor && key === "g") run = () => editor.go();
        if (editor && (key === "h" || (key === "f" && !e.shiftKey)))
          run = () => editor.search();
        if (run) {
          e.preventDefault();
          e.stopPropagation();
          run();
        }
      },
      true,
    );
    el(".commit").onclick = selectCommit;
    el(".save").onclick = save;
    el(".tree").onclick = safe(() => {
      onlyChanged = false;
      return tree();
    });
    el(".changed").onclick = safe(() => {
      onlyChanged = true;
      return tree();
    });
    el(".find").onclick = () => editor.search();
    el(".go").onclick = () => editor.go();
    el(".names").onclick = safe(() => search(false));
    el(".code").onclick = safe(() => search(true));
    el(".lookup input").onkeydown = (e) => {
      if (e.key === "Enter") {
        el(e.target.dataset.code ? ".code" : ".names").click();
        delete e.target.dataset.code;
      }
    };
    function splitDiff(data) {
      let left = [],
        right = [],
        minus = [],
        plus = [];
      function flush() {
        for (let i = 0; i < Math.max(minus.length, plus.length); i++) {
          left.push(minus[i] ?? " ");
          right.push(plus[i] ?? " ");
        }
        minus = [];
        plus = [];
      }
      for (const l of data.split("\n")) {
        if (l.startsWith("diff --git ") || l.startsWith("@@")) flush();
        if (l.startsWith("-")) minus.push(l);
        else if (l.startsWith("+")) plus.push(l);
        else {
          flush();
          left.push(l);
          right.push(l);
        }
      }
      flush();
      const pane = (lines) =>
        "<pre>" +
        lines
          .map(
            (l) =>
              '<span class="' +
              (l.startsWith("+") ? "plus" : l.startsWith("-") ? "minus" : "") +
              '">' +
              esc(l) +
              "</span>",
          )
          .join("\n") +
        "</pre>";
      return (
        '<div class="splitPatch"><b>比较起点</b><b>比较终点</b>' +
        pane(left) +
        pane(right) +
        "</div>"
      );
    }
    async function compare(file, rev = "baseline", to = null) {
      if (dirty()) throw Error("请先提交修改再比较 Git 快照");
      const data = await call("diff", {
        rev,
        to,
        path: file,
      });
      modal(
        "<h2>版本差异 · " +
          esc(file || "全部文件") +
          " · " +
          rev.slice(0, 9) +
          " → " +
          (to || "HEAD").slice(0, 9) +
          '</h2><div class="toolbar"><button id="unified">统一视图</button><button id="side">左右对比</button><button id="scope">' +
          (file ? "所有文件" : "仅当前文件") +
          '</button></div><div class="patch"></div>' +
          (data.truncated ? "<p>内容超过 2 MiB，显示部分差异。</p>" : ""),
        true,
      );
      const patch = document.querySelector(".patch");
      $("scope").disabled = !path;
      $("scope").onclick = safe(() => compare(file ? "" : path, rev, to));
      $("unified").onclick = () =>
        (patch.innerHTML = data.text
          ? "<pre>" +
            data.text
              .split("\n")
              .map(
                (l) =>
                  '<span class="' +
                  (l.startsWith("+")
                    ? "plus"
                    : l.startsWith("-")
                      ? "minus"
                      : "") +
                  '">' +
                  esc(l) +
                  "</span>",
              )
              .join("\n") +
            "</pre>"
          : "<p>没有差异</p>");
      $("side").disabled = !data.text;
      $("side").onclick = () => {
        patch.innerHTML = splitDiff(data.text);
        const [a, b] = patch.querySelectorAll("pre");
        for (const [x, y] of [
          [a, b],
          [b, a],
        ])
          x.onscroll = () => {
            if (y.scrollTop !== x.scrollTop) y.scrollTop = x.scrollTop;
          };
      };
      $("unified").click();
    }
    el(".diff").onclick = safe(() => compare(""));
    async function showGraph(limit = 150, selected) {
      const seq = ++epoch,
        g = await call("graph", { limit });
      if (disposed || seq !== epoch) return;
      drawGit(el(".files"), g, selected, async (action, rev, name = "", to) => {
        if (action === "more")
          return showGraph(Math.min(5000, limit + 150), rev);
        if (action === "refresh") return showGraph(limit);
        if (action === "compare") return compare("", rev, to || g.head);
        if (action === "build") return compileForm(rev);
        if (action === "info") {
          const row = g.rows.find((r) => r.id === rev),
            d = await call("inspect", { rev });
          modal(
            "<h2>提交详情</h2><p>" +
              esc(row.subject) +
              "</p><p>" +
              esc(row.author + " · " + row.date) +
              "</p><code>" +
              rev +
              "</code><p>父提交 " +
              (row.parents.join(" · ") || "无") +
              "</p><p>" +
              esc(
                g.kernels
                  .filter((k) => k.revision === rev)
                  .map((k) => "K" + k.id + " " + k.name + " · " + k.status)
                  .join(" / "),
              ) +
              "</p><h3>相对第一父提交的文件变化 · " +
              d.count +
              "</h3><pre>" +
              esc(d.paths.join("\n")) +
              (d.count > 500 ? "\n仅显示前 500 项" : "") +
              "</pre>",
            true,
          );
          return;
        }
        if (saving || dirty()) throw Error("请先提交修改或关闭已修改的标签");
        if (
          (head && head !== g.head) ||
          info.history[0][0] !== g.head ||
          info.branch !== g.branch
        )
          throw Error("工作区已变化，请刷新页面");
        const keep = path;
        saving = true;
        root.inert = true;
        try {
          if (action === "take") {
            if (!keep) throw Error("请先在目录树中打开文件");
            const old = await call("historical", { rev, path: keep });
            if (old.head !== g.head) throw Error("源码已变化，请刷新");
            closeTab(keep, true);
            await open(keep, null, old.text);
            return;
          }
          await call("ref", {
            action,
            rev,
            name,
            head: g.head,
            branch: g.branch,
          });
          for (const n of [...tabs.keys()]) closeTab(n, true);
          info = await call("status");
          head = info.history[0][0];
          sync();
          await showGraph(limit);
          if (keep) await open(keep);
        } finally {
          saving = false;
          root.inert = false;
          title();
        }
      });
    }
    el(".gitTree").onclick = safe(() => showGraph());
    root.openFile = open;
    root.dirty = dirty;
    el(".compile").onclick = safe(() => compileForm(info.history[0][0]));
    sync();
    await tree();
  }
  await load();
}
