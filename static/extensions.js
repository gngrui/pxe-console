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
                  esc(a) + (local && r.arch === "all" ? " (all)" : ""),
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
      headers: { Authorization: "Bearer " + token },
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
        : '<label>构建方式</label><select id="method"><option value="full">完整构建</option><option value="base">冻结基础镜像 · Debian 官方内核</option><option value="derived">增量构建 · 继承基础镜像</option></select><select id="parent" hidden></select><label>内核版本</label><select id="kversion"></select><div id="packageBlock"><div class="toolbar" id="presetBar"></div><div id="choices"></div><label>本次追加 APT 包（空格或换行分隔）</label><textarea id="packages" placeholder="fio htop sysstat"></textarea></div>' +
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
    $("method").onchange = mode;
    $("arch").onchange = () => {
      update();
      presets();
      $("method").value = "full";
      mode();
    };
    mode();
    update();
    presets();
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
    dirty = false,
    timer,
    disposed = false,
    expanded = new Set([""]),
    onlyChanged = false;
  const el = (q) => root.querySelector(q);
  const guard = () => !dirty || confirm("当前文件有未保存内容，放弃修改？");
  const before = (e) => {
    if (dirty) {
      e.preventDefault();
      e.returnValue = "";
    }
  };
  window.addEventListener("beforeunload", before);
  root.dispose = () => {
    disposed = true;
    clearTimeout(timer);
    window.removeEventListener("beforeunload", before);
    editor?.destroy();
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
      '<div class="toolbar kernelbar"><strong></strong><button class="save primary">保存快照</button><button class="compile">编译</button><button class="find">查找</button><button class="go">跳行</button><button class="diff">查看差异</button><select class="history"></select><button class="one">恢复文件</button><button class="all danger">恢复全部</button></div><div class="panes"><div class="explorer"><div class="lookup"><input placeholder="文件名或代码" value="sd.c"><button class="names">文件</button><button class="code">代码</button></div><div class="toolbar"><button class="tree">目录树</button><button class="changed"></button></div><div class="files"></div></div><div class="source"><div class="filename">选择左侧文件，或搜索 sd_probe</div><div class="cmHost"></div></div></div>';
    function title() {
      el(".filename").textContent = path + (dirty ? " * 未保存" : "");
      el(".save").disabled = !dirty;
      el(".one").disabled = el(".find").disabled = el(".go").disabled = !path;
    }
    async function open(name, line) {
      if (!guard()) return;
      const data = await call("read", { path: name });
      editor?.destroy();
      path = name;
      dirty = false;
      head = data.head;
      editor = openCode(el(".cmHost"), data.text, () => {
        dirty = true;
        title();
      });
      title();
      if (line) editor.jump(line);
    }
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
        info.base.split("\n")[0] + " · " + info.history[0][0].slice(0, 8);
      el(".kernelbar strong").title = info.base;
      el(".changed").textContent = "仅改动 (" + info.changed.length + ")";
      el(".history").innerHTML =
        '<option value="baseline">原始基线</option>' +
        info.history
          .slice(1)
          .map(
            ([hash, date, msg]) =>
              '<option value="' +
              hash +
              '">' +
              hash.slice(0, 8) +
              " · " +
              esc(date + " " + msg) +
              "</option>",
          )
          .join("");
      title();
    }
    const save = safe(async () => {
      if (!dirty) return;
      const message = prompt("快照说明", "修改 " + path);
      if (message === null) return;
      const text = editor.value(),
        name = path;
      const result = await call("save", { path: name, text, message, head });
      if (name === path) {
        head = result.head;
        dirty = editor.value() !== text;
      }
      info = await call("status");
      sync();
      await tree();
    });
    root.onkeydown = (e) => {
      if (e.ctrlKey && e.key.toLowerCase() === "s") {
        e.preventDefault();
        save();
      }
    };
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
      if (e.key === "Enter") el(".names").click();
    };
    el(".diff").onclick = safe(async () => {
      if (dirty) throw Error("请先保存快照再比较");
      const data = await call("diff", { rev: el(".history").value });
      modal(
        '<h2>所选版本 → 当前快照 · 全部文件</h2><pre class="patch">' +
          data.text
            .split("\n")
            .map(
              (line) =>
                '<span class="' +
                (line.startsWith("+")
                  ? "plus"
                  : line.startsWith("-")
                    ? "minus"
                    : "") +
                '">' +
                esc(line) +
                "</span>",
            )
            .join("\n") +
          (data.truncated ? "\n差异超过 2 MiB，已截断" : "") +
          "</pre>" +
          (data.text ? "" : "<p>没有差异</p>"),
        true,
      );
    });
    function restore(all) {
      return safe(async () => {
        const h = el(".history");
        if (
          !guard() ||
          !confirm(
            "确认将 " +
              (all ? "所有源码" : path) +
              " 恢复到 " +
              h.selectedOptions[0].text +
              "？",
          )
        )
          return;
        await call("restore", {
          rev: h.value,
          head: head || info.history[0][0],
          path: all ? "" : path,
        });
        dirty = false;
        info = await call("status");
        sync();
        await tree();
        if (path) await open(path);
      });
    }
    root.openFile = open;
    root.dirty = () => dirty;
    el(".compile").onclick = safe(compileForm);
    el(".one").onclick = restore(false);
    el(".all").onclick = restore(true);
    sync();
    await tree();
  }
  await load();
}
