// A lane contains the next ancestor expected on that line.
function drawGit(container, g, selected, act) {
  const panel = document.createElement("div");
  panel.className = "gitGraph";
  panel.innerHTML =
    '<div class="gitTools"><div><select aria-label="切换分支"></select><button data-git="refresh">刷新</button></div><div><button data-git="checkout">切换到提交</button><button data-git="new">新建分支</button><button data-git="build">编译此提交</button></div><div><button data-git="compare">对比当前</button><button data-git="take" title="将所选版本的当前文件载入编辑器，不提交">取出当前文件</button><select aria-label="Git 操作"><option value="">更多操作</option></select></div><small></small></div><div class="gitLog"></div>';
  container.replaceChildren(panel);
  const [branch, more] = panel.querySelectorAll("select"),
    log = panel.lastChild,
    notice = panel.querySelector("small");
  const heads = g.refs.filter((x) => x.kind === "heads");
  if (!g.branch)
    branch.add(new Option("分离 HEAD · " + g.head.slice(0, 8), ""));
  for (const h of heads) branch.add(new Option("分支 / " + h.name, h.name));
  branch.value = g.branch;
  branch.onchange = safe(async () => {
    const h = heads.find((x) => x.name === branch.value);
    branch.value = g.branch;
    if (h) await act("switch", h.id, h.name);
  });
  const commands = {
    info: "提交详情与文件",
    parent: "与父提交比较",
    mark: "设为比较起点",
    pair: "与起点比较",
    tag: "添加标签",
    untag: "删除标签",
    rename: "重命名当前分支",
    delete: "删除已合并分支",
    merge: "合并到当前分支",
    "cherry-pick": "拣选此提交",
    revert: "反向提交",
  };
  for (const [k, v] of Object.entries(commands)) more.add(new Option(v, k));
  let chosen, mark;
  function pick(row) {
    chosen = row;
    panel.querySelector(".picked")?.classList.remove("picked");
    const node = log.querySelector('[data-id="' + row.id + '"]');
    node.classList.add("picked");
    notice.textContent =
      "已选 " +
      row.id.slice(0, 9) +
      (mark ? " · 比较起点 " + mark.slice(0, 9) : " · 单击选择，双击查看详情");
    panel.querySelector("[data-git=checkout]").disabled =
      row.id === g.head && !g.branch;
  }
  const run = safe(async (a) => {
    const rev = chosen.id;
    let name = "";
    if (a === "mark") {
      mark = rev;
      return pick(chosen);
    }
    if (a === "parent" || a === "pair") {
      const left = a === "parent" ? chosen.parents[0] : mark;
      if (!left)
        throw Error(a === "parent" ? "这是初始提交" : "请先选择比较起点");
      return act("compare", left, "", rev);
    }
    if (["new", "tag", "rename"].includes(a)) {
      name = prompt(
        a === "new"
          ? "从 " + rev.slice(0, 9) + " 新建并切换到分支"
          : commands[a],
        a === "rename" ? g.branch : "",
      );
      if (!name) return;
    }
    if (["delete", "untag"].includes(a)) {
      const names = g.refs
        .filter(
          (x) =>
            x.id === rev &&
            x.kind === (a === "delete" ? "heads" : "tags") &&
            !["baseline", "main"].includes(x.name) &&
            (a !== "delete" || x.name !== g.branch),
        )
        .map((x) => x.name);
      if (!names.length) throw Error("所选提交没有可删除的引用");
      name = prompt(commands[a] + "，输入名称确认：" + names.join("、"));
      if (!name) return;
      if (!names.includes(name)) throw Error("名称不匹配");
    }
    if (
      a === "checkout" &&
      !confirm(
        "将全部源码切换到 " +
          rev.slice(0, 10) +
          "（分离 HEAD）。保留原分支，不生成新提交。",
      )
    )
      return;
    if (
      ["merge", "cherry-pick", "revert"].includes(a) &&
      !confirm(
        commands[a] +
          " " +
          rev.slice(0, 10) +
          " → " +
          (g.branch || "分离 HEAD") +
          "？",
      )
    )
      return;
    await act(a, rev, name);
  });
  more.onchange = () => {
    const a = more.value;
    more.value = "";
    if (a) run(a);
  };
  for (const b of panel.querySelectorAll("[data-git]"))
    b.onclick = () => run(b.dataset.git);
  const lanes = [],
    color = (i) => ["#1266ac", "#00836c", "#9154af", "#ac6600"][i % 4],
    x = (i) => 10 + 13 * i;
  for (const r of g.rows) {
    if (!lanes.includes(r.id)) lanes.push(r.id);
    const before = [...lanes],
      i = before.indexOf(r.id);
    lanes.splice(i, 1, ...r.parents.filter((p) => !before.includes(p)));
    let lines = "";
    const line = (a, b, y, z, c) =>
      (lines +=
        '<path d="M' +
        x(a) +
        " " +
        y +
        " L" +
        x(b) +
        " " +
        z +
        '" stroke="' +
        color(c) +
        '" stroke-width="2"/>');
    before.forEach((id, j) => {
      if (j !== i) line(j, lanes.indexOf(id), 0, 50, j);
      else if (r.parents.length || g.rows.length > 1) {
        if (
          log.childElementCount &&
          log.lastChild.dataset.next.split(",").includes(id)
        )
          line(i, i, 0, 25, i);
      }
    });
    for (const p of r.parents)
      line(i, lanes.indexOf(p), 25, 50, lanes.indexOf(p));
    const node = document.createElement("button");
    node.className = "gitNode";
    node.dataset.id = r.id;
    node.dataset.next = lanes.join(",");
    const badges = [
      ...(r.id === g.head ? ["HEAD"] : []),
      ...g.refs
        .filter((f) => f.id === r.id)
        .map((f) => (f.kind === "tags" ? "#" : "") + f.name),
      ...g.kernels.filter((k) => k.revision === r.id).map((k) => "K" + k.id),
    ];
    node.title = [r.id, ...badges, r.subject, r.author].join("\n");
    node.innerHTML =
      '<svg style="width:' +
      (10 + x(Math.max(lanes.length, before.length) - 1)) +
      'px;height:50px;stroke:none" aria-hidden="true">' +
      lines +
      '<circle cx="' +
      x(i) +
      '" cy="25" r="5" fill="' +
      color(i) +
      '"/></svg><span><strong>' +
      esc(r.subject) +
      "</strong><span><code>" +
      r.id.slice(0, 9) +
      "</code> " +
      badges.map((t) => "<b>" + esc(t) + "</b>").join(" ") +
      " " +
      esc(r.date) +
      "</span></span>";
    node.onclick = () => pick(r);
    node.ondblclick = () => run("info");
    log.append(node);
  }
  if (g.more && g.rows.length < 5000) {
    const b = document.createElement("button");
    b.textContent = "加载更多历史";
    b.onclick = () => run("more");
    log.append(b);
  }
  pick(g.rows.find((r) => r.id === (selected || g.head)) || g.rows[0]);
  log.querySelector(".picked").scrollIntoView({ block: "nearest" });
}
