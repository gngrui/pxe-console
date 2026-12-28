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
function saveConfig(name,text){
  const a=document.createElement("a");
  a.download=name;
  a.href=URL.createObjectURL(new Blob([text],{type:"text/plain;charset=utf-8"}));
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
function configTable(rows,final){
  return rows.length?table(["配置项","基准","提交",...(final?["最终","结果"]:[])],
    rows.map(r=>tr(r.slice(0,final?5:3).map(x=>esc(x??"—"))))):"<p>没有配置变化。</p>";
}
async function showConfig(id){
  const r=await compilation("comparison",{id});
  modal('<h2>K'+Number(id)+' · 配置差异</h2><p>'+esc(r.source)+
    '　— 表示未记录该项。构建调整包含平台要求和内核依赖变更。</p><div class="toolbar" id="configDownloads"></div>'+
    '<div class="toolbar"><input id="diffFilter" placeholder="搜索 CONFIG"><label><input type="checkbox" id="onlyEdit"> 仅查看编辑项</label><span id="diffCount"></span></div><div id="configRows"></div>',true);
  for(const [key,label] of [["baseline","基准"],["config","提交"],["final","最终"]]){
    if(!r[key])continue;
    const b=document.createElement("button");b.textContent="下载"+label;
    b.onclick=()=>saveConfig("K"+id+"-"+key+".config",r[key]);$("configDownloads").append(b);
  }
  $("onlyEdit").disabled=!r.baseline;
  function draw(){
    const rows=r.rows.filter(x=>x[0].toUpperCase().includes($("diffFilter").value.trim().toUpperCase())&&(!$("onlyEdit").checked||x[1]!==x[2]));
    $("diffCount").textContent=rows.length+" 项"+(!r.final?" · 尚无最终配置":"");
    $("configRows").innerHTML=configTable(rows,!!r.final);
  }
  $("diffFilter").oninput=$("onlyEdit").onchange=draw;draw();
}
async function compileForm(pinned) {
  const [src, settings] = await Promise.all([
    api("kernel/status", {}),
    compilation("list"),
  ]);
  if (!src.ready) throw Error("请先在内核管理页导入 Debian 源码");
  if (workspaces.kernel?.dirty?.()) throw Error("请先保存当前编辑的源码");

  if (typeof pinned === "string" && !src.history.some(([h]) => h === pinned))
    src.history.unshift([pinned, "", "Git 树选择"]);
  const opts = src.history
    .map(
      ([hash, day, msg]) =>
        '<option value="' +
        hash +
        '">' +
        hash.slice(0, 9) +
        " · " +
        esc(day + " " + msg) +
        "</option>",
    )
    .join("");
  modal(
    '<h2>编译内核 · amd64</h2><div id="compileSettings"><label for="kname">版本名称</label><input id="kname" maxlength="64" placeholder="例如 scsi-debug-01"><label>源码快照</label><select id="ksnapshot">' +
      opts +
      '<option value="baseline">原始基线</option></select>' +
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
      '<label for="kmode">编译模式</label><select id="kmode"><option value="incremental">增量（首次自动完整）</option><option value="full">完整 · 清空上次缓存</option></select>' +
      '<label for="kthreads">并发数（1–4）</label><input id="kthreads" type="number" value="3" min="1" max="4">' +
      '<p>每次编译生成独立版本号。关闭调试符号并重置发行版证书路径。仅用于可信测试环境，内核未做 Secure Boot 签名。</p></div><button class="primary" id="save">开始编译</button>',
    true,
  );
  if (typeof pinned === "string") $("ksnapshot").value = pinned;
  $("dialogContent").insertAdjacentHTML("beforeend",`
    <section id="configPane">
      <div class="toolbar"><b>.config</b>
        <button id="cfgFind" title="Ctrl+F / Ctrl+H">查找与替换</button>
        <button id="cfgGo" title="Ctrl+G">跳转行</button>
        <button id="cfgReset">恢复基准</button><button id="cfgPreview">检查差异</button>
        <button id="cfgExport">下载配置</button><button id="cfgExpand">展开编辑</button>
      </div>
      <div id="driverHint"></div><div id="cfgHint" role="status">选择配置来源后可直接编辑。y 内建，m 模块，# CONFIG_… is not set 禁用。</div>
      <div id="cfgHost" hidden></div>
      <div id="cfgChanges" hidden></div>
    </section>`);
  const host=$("cfgHost"),hint=$("cfgHint"),file=$("kfile"),preset=$("kpreset"),changes=$("cfgChanges");
  const pane=$("configPane"),expand=$("cfgExpand"),dialog=$("modal");
  let baseline="",filename="",seq=0,loaded="",source="",editor=null;
  function clearPreview(){
    changes.replaceChildren();
    changes.hidden=true;
  }
  function mount(text){
    editor?.destroy();
    editor=null;
    clearPreview();
    host.hidden=text===null;
    for(const button of pane.querySelectorAll("button"))button.disabled=host.hidden;
    $("save").disabled=host.hidden;
    if(host.hidden)return;
    editor=openCode(host,text,()=>{
      clearPreview();
      hint.textContent=filename+(editor.value()!==baseline?" · 与基准不同":" · 基准原文");
    });
  }
  mount(null);
  dialog.addEventListener("close",()=>{
    ++seq;
    editor?.destroy();
    editor=null;
  },{once:true});
  function toggle(){
    const wide=pane.classList.toggle("expanded");
    expand.textContent=wide?"返回编译设置":"展开编辑";
    $("dialogContent").scrollTop=0;
    host.querySelector(".cm-content")?.focus({preventScroll:true});
  }
  expand.onclick=toggle;
  $("cfgFind").onclick=()=>editor.search();
  $("cfgGo").onclick=()=>editor.go();
  pane.onkeydown=e=>{
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="g"&&editor){e.preventDefault();editor.go();}
    if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="h"&&editor){
      e.preventDefault();editor.search();
    }
  };
  async function read(skip=false){
    const ticket=++seq,local=file.files[0];
    file.hidden=!!preset.value;
    if(skip!==true && editor && editor.value()!==loaded && !confirm("切换配置来源将清除尚未提交的编辑，继续吗？")){
      preset.value=source;file.hidden=!!source;return;
    }
    mount(null);baseline="";$("driverHint").textContent="";
    hint.textContent="读取配置…";
    try{
      const key=preset.value;
      if(!key&&(!local||local.size>1048576))throw Error("请选择 1 MiB 以内的配置文件");
      const data=key?(await compilation("preset",{preset:key})).config:await local.text();
      if(ticket!==seq)return;
      source=key;filename=key||local.name;baseline=data.replace(/\r\n?/g,"\n");
      const result=await compilation("defaults",{baseline,revision:$("ksnapshot").value});
      if(ticket!==seq)return;
      $("driverHint").textContent="默认配置包含网迅千兆、万兆及 MLX4/5 以太网。"+(result.raid?"灵达选项 CONFIG_"+result.raid:"未识别灵达 ps3stor 构建选项，无法自动启用。");
      loaded=result.config;mount(loaded);
      hint.textContent=filename+(loaded!==baseline?" · 已应用驱动默认值，可手动修改或恢复基准":" · 基准原文");
    }catch(e){if(ticket===seq)hint.textContent=e.message;}
  }
  preset.onchange=file.onchange=read;
  let snapshot=$("ksnapshot").value;
  $("ksnapshot").onchange=()=>{
    if(editor && editor.value()!==loaded && !confirm("切换快照将重新加载配置，继续吗？")){
      $("ksnapshot").value=snapshot;return;
    }
    snapshot=$("ksnapshot").value;
    if(baseline||file.files.length||preset.value)read(true);
  };
  $("cfgReset").onclick=()=>{
    if(editor && confirm("恢复原始基准配置？这也会撤销默认驱动预设。")){
      mount(baseline);
      hint.textContent=filename+" · 基准原文";
    }
  };
  $("cfgExport").onclick=()=>saveConfig("pxe.config",editor.value());
  $("cfgPreview").onclick=safe(async()=>{
    const config=editor.value(),ticket=seq;
    const r=await compilation("preview",{baseline,config});
    if(ticket!==seq||config!==editor?.value())return;
    changes.innerHTML=configTable(r.rows,false);
    changes.hidden=false;
    hint.textContent="相对基准修改 "+r.rows.length+" 项";
    changes.scrollTop=0;
  });
  $("save").onclick = safe(async () => {
    const values = {
      name: $("kname").value.trim(),
      revision: $("ksnapshot").value,
      mode: $("kmode").value,
      jobs: Number($("kthreads").value),
      preset: $("kpreset").value,
    };
    if (!values.name) throw Error("请输入版本名称");
    if(!editor || !baseline || !editor.value())throw Error("请先载入并编辑配置");
    Object.assign(values,{baseline,filename,config:editor.value(),preset:source});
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
              row.revision.slice(0, 10),
              (row.mode === "full" ? "完整" : "增量") + " × " + row.jobs,
              esc(buildLabels[row.status] || row.status),
              Math.max(
                0,
                Math.floor((row.finished || Date.now() / 1000) - row.created),
              ) + " 秒",
              '<button data-info="' +
                row.id +
                '">日志</button><button data-config-id="'+row.id+'">配置差异</button>' +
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
            if (b.dataset.configId) return showConfig(b.dataset.configId);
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
                  "当前源码已变化，请先核对快照 " +
                    current.revision.slice(0, 10),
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
