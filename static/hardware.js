const hwCall = (ids, op = "read") => api("hardware", { ids, op });
function scanLabel(d, i) {
  if (i.inspection_supported === false || (typeof detectDeviceProfile === "function" && !detectDeviceProfile(i))) {
    return `<span class="scan9" title="当前后端仅针对中科可控 R6240H0、曙光 H620-G30 执行硬件抓取">非采集机型</span>`;
  }
  const age = ageScan(i),
    status =
      { running: "扫描中", failed: "扫描失败", pending: "等待响应" }[
        d.scan_state
      ] ||
      (!["0.9", "0.10.0", "0.10.1", "0.11.2", "0.12.0", "0.16.0", "0.17.1", "0.17.2", "0.19.0", "0.19.6"].includes(i.agent_version)
        ? "旧 Agent"
        : i.issues?.length
          ? "部分缺失"
          : "");
  return `<span class="scan9" title="${i.scan_received ? esc(date(i.scan_received)) : "暂无记录"}">${i.scan_received ? "上次 " + age : age}${status ? " · " + status : ""}</span>`;
}
const detail = safe(async (d, active) => {
  if (!d) return;
  const [row] = await hwCall([d.id]);

  row.received = performance.now();
  displayHardware(row, active);
});
async function requestScan(ids) {
  if (!ids.length) throw Error("请先选择设备");
  await hwCall(ids, "scan");
  if (!$("modal").open) await refresh();
}
document.addEventListener(
  "click",
  safe(async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-rescan")) return requestScan([...selected]);
    if (b.hasAttribute("data-report")) {
      const ds = state.devices.filter(
        (d) => !selected.size || selected.has(d.id),
      );
      if (!ds.length) throw Error("尚无设备");
      if (
        !selected.size &&
        !confirm("未勾选设备，导出全部 " + ds.length + " 台？")
      )
        return;
      const all = [];
      for (let n = 0; n < ds.length; n += 10)
        all.push(...(await hwCall(ds.slice(n, n + 10).map((d) => d.id))));
      report(all);
    }
  }),
);
const canon = (v) =>
  String(v || "")
    .trim()
    .toLowerCase()
    .replace(/^(0x|naa\.)/, "")
    .replace(/[ :-]/g, "");
function raidInfo(i) {
  const ctrl = new Map(),
    pd = new Map(),
    vd = new Map(),
    issues = [];
  const disks = arr(i.disks?.blockdevices).filter((x) => x.type === "disk");
  for (const [key, res] of Object.entries(i.raid || {})) {
    if (/^(ssacli|arcconf)$/.test(key)) {
      let label=key+(key==="arcconf"?" /c1":""),slot="",fields={};
      const flush=()=>{
        if (!slot || !Object.keys(fields).length) return;
        if (fields["device type"] && !/hard drive|disk|ssd/i.test(fields["device type"])) return;
        const pos=fields["reported location"]||slot;
        pd.set(label+" "+pos,[label,pos,slot,"",fields.model,fields["serial number"],fields.wwn,
          fields["firmware revision"]||fields.firmware||fields["firmware version"],
          fields.size||fields["total size"],fields["interface type"]||fields["transfer speed"],
          fields["media type"]||fields["ssd"]||fields["drive technology"],fields.status||fields.state,
          fields["logical sector size"],fields["negotiated link rate"],fields["current temperature (c)"]]);
      };
      for (const line of commandText(res).split(/\r?\n/)) {
        const adapter=line.match(/^\s*(.*Smart Array.*? in Slot \S+)/i);
        const start=line.match(/^\s*(?:physicaldrive\s+|Device\s*#)(\S+)/i);
        if(adapter || start || /^\s*(?:logicaldrive|array\s+\S+|unassigned|Enclosure\s+\d+)/i.test(line)){
          flush(); fields={};slot=start?.[1]||"";
          if(adapter) label=key+" "+adapter[1];
        } else if(slot){
          const kv=line.match(/^\s*([^:]+):\s*(.+)$/);
          if(kv) fields[kv[1].trim().toLowerCase()]=kv[2].trim();
        }
      }
      flush();continue;
    }
    let raw;
    try {
      raw = JSON.parse(commandText(res));
    } catch {
      issues.push([key, "输出非 JSON 或已截断"]);
      continue;
    }
    for (const c of arr(raw?.Controllers)) {
      const status = c["Command Status"] || {},
        r = c["Response Data"] || {},
        id = status.Controller ?? r.Basics?.Controller;
      if (id == null || status.Status === "Failure") {
        issues.push([key, status.Description || "无法识别控制器"]);
        continue;
      }
      const label = key.split("_")[0] + " /c" + id;
      if (r.Basics || r.Version) {
        const b = r.Basics || {},
          v = r.Version || {};
        ctrl.set(label, [
          label,
          b.Model,
          b["Serial Number"],
          b["PCI Address"],
          v["Firmware Package Build"] || v["FW Package Build"],
          v["Firmware Version"],
          v["Driver Name"],
          v["Driver Version"],
          b["Current Personality"],
        ]);
      }
      // Some controllers return a separate detail object without a PD LIST.
      const lists=Object.entries(r);
      for(const [path,info] of Object.entries(r)){
        const m=path.match(/^Drive \/c(\d+)(?:\/e(\d+))?\/s(\d+) - Detailed Information$/i);
        if(!m || String(id)!==m[1] || !info)continue;
        const loc=(m[2]||"")+":"+m[3];
        lists.push([path.replace(/ - Detailed Information$/i,""),[{"EID:Slt":loc}]]);
      }
      for (const [name, list] of lists) {
        if (!Array.isArray(list)) continue;
        for (const disk of list) {
          if (!disk || typeof disk !== "object") continue;
          const slot = disk["EID:Slt"],
            group = disk["DG/VD"];
          if (slot != null) {
            const k = label + " " + slot,
              old = pd.get(k) || [];
            const [enc, slt] = String(slot).split(":");
            const prop =
              r[
                "Drive /c" +
                  id +
                  "/e" +
                  enc +
                  "/s" +
                  slt +
                  " - Detailed Information"
              ] ||
              r[name + " - Detailed Information"] ||
              {};
            const a = Object.assign({},...Object.values(prop).filter(v=>v && typeof v==="object" && !Array.isArray(v)),disk);
            const pick=(...keys)=>keys.map(key=>a[key]).find(v=>v!=null && String(v).trim()!=="");
            const row=[label,slot,disk.DID,disk.DG,pick("Model","Model Number","Model Number "),
              String(pick("SN","Serial Number","Serial number")??"").trim(),pick("WWN","WWID"),
              pick("Firmware Revision","Firmware Version","FW Rev","Firmware revision"),
              pick("Size","Raw size","Raw Size","Coerced size"),pick("Intf","Interface","Interface Type"),
              pick("Med","Media Type","Media"),pick("State","Drive State"),pick("SeSz","Logical Sector Size"),
              pick("Link Speed","Device Speed","Negotiated Link Speed"),pick("Drive Temperature","Temperature"),
              pick("Media Error Count"),pick("Other Error Count"),pick("Predictive Failure Count"),
              pick("S.M.A.R.T alert flagged by drive","SMART alert flagged by drive"),pick("Manufacturer Id","Manufacturer")];
            pd.set(k,row.map((v,n)=>v==null||v===""?old[n]:v));
          }
          if (group != null) {
            const num = String(group).split("/")[1],
              k = label + " " + group,
              old = vd.get(k) || [];
            const a =
              r["VD" + num + " Properties"] ||
              r["VD " + num + " Properties"] ||
              {};
            const naa = a["SCSI NAA Id"] || old[6],
              os = a["OS Drive Name"] || old[9];
            const ident = canon(naa);
            const matches = disks.filter(
              (d) =>
                ident.length >= 16 &&
                /^[0-9a-f]+$/.test(ident) &&
                !/^0+$/.test(ident) &&
                canon(d.wwn) === ident,
            );
            const byPath = disks.find((d) => d.path && d.path === os);
            const conflict =
              matches.length > 1 ||
              (byPath && matches.length && matches[0] !== byPath) ||
              (byPath && byPath.wwn && naa && canon(byPath.wwn) !== ident);
            const found = conflict ? null : matches[0] || byPath;
            vd.set(k, [
              label,
              group,
              disk.TYPE,
              disk.Size,
              disk.State,
              disk.Cache,
              naa,
              found?.path || "未匹配",
              found?.hctl,
              os,
              conflict
                ? "标识冲突"
                : matches.length
                  ? "NAA / WWN"
                  : found
                    ? "控制器路径"
                    : "标识不足",
              a["Strip Size"] || old[11],
              a["Boot VD"] ?? old[12],
            ]);
          }
        }
      }
    }
  }
  return {
    ctrl: [...ctrl.values()],
    pd: [...pd.values()],
    vd: [...vd.values()],
    issues,
  };
}
function topology(i) {
  const { ctrl, pd, vd } = raidInfo(i);
  const ids = new Set([...ctrl, ...pd, ...vd].map((r) => r[0]));
  return (
    [...ids]
      .map((id) => {
        const drives = pd.filter((p) => p[0] === id);
        return (
          '<section class="topo9"><b>' +
          esc(id) +
          "</b>" +
          vd
            .filter((v) => v[0] === id)
            .map((v) => {
              const dg = String(v[1]).split("/")[0];
              const slots = drives
                .filter((p) => /^\d+$/.test(dg) && String(p[3]) === dg)
                .map((p) => p[1]);
              return (
                "<div>" +
                esc(
                  "槽位 " +
                    (slots.join(", ") || "未知") +
                    " → DG/VD " +
                    v[1] +
                    " · " +
                    v[2] +
                    " → " +
                    v[7] +
                    " · " +
                    v[10],
                ) +
                "</div>"
              );
            })
            .join("") +
          "</section>"
        );
      })
      .join("") || "<p>未识别到 StorCLI 拓扑。请查看采集诊断和原始数据。</p>"
  );
}
function extraGroups(i) {
  const out = [],
    add = (name, columns, rows) => out.push({ name, columns, rows });
  const r = raidInfo(i),
    s = i.system || {},
    ctrl = arr(i.nvme_ctrl),
    disks = arr(i.disks?.blockdevices).filter((d) => d.type === "disk");
  const issue = [...r.issues];
  for (const [k, v] of Object.entries(i))
    if (v && v.rc != null && v.rc !== 0)
      issue.push([k, "rc=" + v.rc + " " + commandText(v).slice(0, 180)]);
  for (const k of i.issues || [])
    if (!issue.some((x) => x[0] === k)) issue.push([k, "未采集"]);
  for (const [k, v] of Object.entries(i.smart || {}))
    if (v?.rc) issue.push([k, commandText(v).slice(0, 150)]);
  if (!i.agent_version)
    issue.push(["Agent", "旧镜像，部分明细需要 v0.9 Agent"]);
  if (!Object.keys(i.raid || {}).length) issue.push(["RAID", "无厂商工具输出"]);
  add(
    "运行环境",
    ["项目", "值"],
    [
      ["Agent", i.agent_version || "旧版"],
      ["内核", i.release],
      ["启动模式", i.boot_mode],
      ["扫描上报", i.scan_received ? date(i.scan_received) : null],
      ["耗时（秒）", i.scan_seconds],
      ["主板", s.board_name],
      ["主板厂商", s.board_vendor],
      ["机箱 SN", s.chassis_serial],
      ["资产编号", s.chassis_asset_tag],
      ["BIOS 日期", s.bios_date],
      ["微码", i.microcode],
    ],
  );
  function dmi(title, key, cols) {
    let rows = commandText(i[key])
      .split(/\n(?=Handle )/)
      .map(fields)
      .filter((r) => r[cols[0]])
      .map((r) => cols.map((c) => r[c]));
    add(title, cols, rows);
  }
  dmi("处理器插槽", "processor", [
    "Socket Designation",
    "Version",
    "Serial Number",
    "Core Count",
    "Thread Count",
    "Current Speed",
    "Status",
  ]);
  dmi("内存阵列", "arrays", [
    "Location",
    "Maximum Capacity",
    "Error Correction Type",
    "Number Of Devices",
  ]);
  dmi("电源", "power", [
    "Location",
    "Name",
    "Manufacturer",
    "Serial Number",
    "Max Power Capacity",
    "Status",
  ]);
  add(
    "健康与扇区",
    [
      "磁盘",
      "逻辑 B",
      "物理 B",
      "温度 °C",
      "通电 h",
      "剩余备用 %",
      "已用寿命 %",
      "介质错误",
    ],
    disks.map((d) => {
      let a = i.smart?.[d.path] || {},
        h = a.nvme_smart_health_information_log || {};
      return [
        d.path,
        d["log-sec"],
        d["phy-sec"],
        a.temperature?.current,
        a.power_on_time?.hours,
        h.available_spare,
        h.percentage_used,
        h.media_errors,
      ];
    }),
  );
  add(
    "NVMe 控制器",
    ["设备", "型号", "SN", "固件", "地址", "传输", "状态", "NQN"],
    ctrl.map((n) => [
      n.name,
      n.model,
      n.serial,
      n.firmware_rev,
      n.address,
      n.transport,
      n.state,
      n.subsysnqn,
    ]),
  );
  add(
    "命名空间",
    ["设备", "NSID", "UUID", "WWID", "EUI", "NGUID"],
    arr(i.namespaces).map((n) => [
      n.name,
      n.nsid,
      n.uuid,
      n.wwid,
      n.eui,
      n.nguid,
    ]),
  );
  add(
    "RAID 控制器",
    ["控制器", "型号", "SN", "PCI", "固件包", "固件", "驱动", "版本", "模式"],
    r.ctrl,
  );
  add(
    "RAID 物理盘",
    [
      "控制器",
      "槽位",
      "DID",
      "DG",
      "型号",
      "SN",
      "WWN",
      "固件",
      "容量",
      "接口",
      "介质",
      "状态","扇区","链路速率","温度","介质错误","其他错误","预测故障","SMART 告警","厂商",
    ],
    r.pd,
  );
  add(
    "RAID 虚拟盘",
    [
      "控制器",
      "DG/VD",
      "级别",
      "容量",
      "状态",
      "缓存",
      "NAA",
      "系统设备",
      "HCTL",
      "上报路径",
      "映射依据",
      "条带",
      "启动盘",
    ],
    r.vd,
  );
  add(
    "PCIe",
    [
      "BDF",
      "类别",
      "厂商",
      "设备",
      "子系统",
      "NUMA",
      "当前速率",
      "宽度",
      "最大速率",
      "最大宽度",
      "驱动",
      "模块","物理槽位","设备名称","候选驱动 / 参考",
    ],
    arr(i.pci_devices).map((p) => [
      p.bdf,
      p.class,
      p.vendor,
      p.device,
      p.subsystem_vendor + ":" + p.subsystem_device,
      p.numa_node,
      p.current_link_speed,
      p.current_link_width,
      p.max_link_speed,
      p.max_link_width,
      p.driver || "未绑定",
      p.module,p.slot,
      (commandText(i.pci||{})||"").split("\n").find(line=>line.startsWith(p.bdf+" ")||
        (String(p.bdf).startsWith("0000:") && line.startsWith(p.bdf.slice(5)+" ")))?.split(": ").slice(1).join(": "),
      p.driver || ({"8088:0101":"ngbe · CONFIG_NGBE","8086:1572":"i40e · CONFIG_I40E",
        "15b3:101b":"mlx5_core · CONFIG_MLX5_CORE"}[canon(p.vendor)+":"+canon(p.device)] || "待核对 PCI ID"),
    ]),
  );
  add(
    "内核模块",
    ["模块", "版本", "源码版本", "引用", "标记", "PCI 驱动 vermagic"],
    arr(i.modules).map((m) => [
      m.name,
      m.version,
      m.srcversion,
      m.refcnt,
      m.taint,
      m.vermagic,
    ]),
  );
  add("BMC 网络", ["项目", "值"], Object.entries(fields(commandText(i.lan))));
  add(
    "FRU",
    ["组件", "属性", "值"],
    commandText(i.fru)
      .split(/(?=FRU Device Description)/)
      .flatMap((b) => {
        const f = fields(b);
        return Object.entries(f).map(([k, v]) => [
          f["FRU Device Description"],
          k,
          v,
        ]);
      }),
  );
  add(
    "传感器",
    ["名称", "读数", "单位", "状态"],
    commandText(i.sensors)
      .split("\n")
      .filter((l) => l.includes("|"))
      .map((l) =>
        l
          .split("|")
          .slice(0, 4)
          .map((x) => x.trim()),
      ),
  );
  add(
    "固件汇总",
    ["类型", "设备", "版本"],
    [
      ["BIOS", s.bios_vendor, i.bios_version],
      ["BMC", i.model, fields(commandText(i.bmc))["Firmware Revision"]],
      ["微码", "CPU", i.microcode],
      ...r.ctrl.map((c) => ["RAID", c[0], c[4] || c[5]]),
      ...r.pd.map((x) => ["物理盘", x[0] + " " + x[1], x[7]]),
      ...ctrl.map((n) => ["NVMe", n.name, n.firmware_rev]),
      ...disks.map((d) => ["磁盘", d.name, d.rev]),
      ...arr(i.network).map((n) => [
        "网卡",
        n.name,
        fields(commandText(n.driver_firmware))["firmware-version"],
      ]),
    ],
  );
  add(
    "采集诊断",
    ["项目", "说明"],
    issue.length ? issue : [["扫描", "未记录到采集错误"]],
  );
  const details=arr(i.nic_vendor);
  add("网卡工具",["PCI 地址","接口","工具","查询状态"],details.map(d=>[d.pci,d.ports,d.tool,d.status]));
  add("网卡厂商参数",["PCI 地址","工具","参数","值"],details.flatMap(d=>arr(d.fields).map(([key,value])=>[d.pci,d.tool,key,value])));
  add("网卡查询输出",["PCI 地址","工具","输出"],details.filter(d=>d.text).map(d=>[d.pci,d.tool,d.text]));
  const bios = i.local_bios || {};
  add("本地固件", ["项目","值"], [["启动环境",bios.mode || "未知"],["BIOS 版本",i.bios_version],
    ["工具来源",bios.source],["Setup 采集",bios.status || "旧镜像，升级 Agent 后可用"]]);
  const attrs=bios.attributes||[];
  add("带内采集诊断",["接口","状态"],[
    ["Linux Firmware Attributes",bios.attributes_error|| (attrs.length?attrs.length+" 项":"未提供可读取参数")],
    ["Linux 运行状态",bios.runtime_error||Object.keys(bios.runtime||{}).length+" 项"],
    ["UEFI 启动项",bios.efi_error||(bios.boot?"已读取":"未获取")],
    ["完整采集时间",bios.timestamp?new Date(bios.timestamp*1000).toLocaleString():"—"],
    ["厂商工具采集时间",bios.vendor_time?new Date(bios.vendor_time*1000).toLocaleString():"—"]
  ]);
  add("固件属性",["接口","参数","当前值","默认值","可选值","类型"],attrs.map(a=>[a.source,a.name,a.value,a.default,a.choices,a.type]));
  add("Linux 实际状态",["项目","当前值"],Object.entries(bios.runtime||{}));
  add("SCELNX",["BIOS 选项","导出值"],Object.entries(bios.values || {}));
  add("UEFI 启动项",["项目","值"],(bios.boot || "").split("\n").filter(Boolean).map(line=>{
    const [key,...rest]=line.split(/\s+/);return [key,rest.join(" ")];
  }));
  if(i.redfish && i.redfish.state !== "disabled") rfGroups(i.redfish, r, add);
  return out;
}
function reportRows(ds) {
  const groups = new Map();
  const prefix = ["设备 ID", "管理 IP", "整机 SN", "扫描上报"];
  function append(name, cols, row) {
    if (!groups.has(name)) groups.set(name, [cols]);
    groups.get(name).push(row);
  }
  for (const d of ds) {
    const i = obj(d.inventory),
      all = inventoryGroups(d),
      meta = [
        d.id,
        d.ip,
        d.serial,
        i.scan_received ? date(i.scan_received) : "未上报",
      ];
    const count = (n) => all.find((g) => g.name === n)?.rows.length || 0;
    append(
      "概览",
      [
        ...prefix,
        "厂商",
        "型号",
        "主机名",
        "镜像",
        "内核",
        "CPU",
        "DIMM",
        "OS 盘",
        "网卡",
        "RAID 物理盘",
        "虚拟盘",
      ],
      [
        ...meta,
        i.vendor,
        i.model,
        i.hostname,
        i.image,
        i.release,
        fields(commandText(i.cpu))["Model name"],
        i.memory?.rc === 0 ? count("内存") : null,
        i.disks?.blockdevices ? count("磁盘") : null,
        i.network ? count("网卡") : null,
        count("RAID 物理盘") || null,
        count("RAID 虚拟盘") || null,
      ],
    );
    for (const g of all) {
      if (g.name.startsWith("RAID ·")) continue;
      for (const row of g.rows)
        append(g.name, [...prefix, ...g.columns], [...meta, ...row]);
    }
  }
  return groups;
}
const zipped = (files) =>
  fflate.zipSync(
    Object.fromEntries(
      Object.entries(files).map(([k, v]) => [k, fflate.strToU8(v)]),
    ),
    { level: 3 },
  );
function xlsx(groups) {
  const ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    pkg = "http://schemas.openxmlformats.org/package/2006/relationships";
  const relationships = (links) =>
    `<Relationships xmlns="${pkg}">${links.map(([type, file], i) => `<Relationship Id="rId${i + 1}" Type="${rel}/${type}" Target="${file}"/>`).join("")}</Relationships>`;
  const files = {
    "_rels/.rels": relationships([["officeDocument", "xl/workbook.xml"]]),
  };
  let sheets = "",
    types = "",
    links = [];
  const xml = (x) =>
    esc(
      clean(x)
        .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, "")
        .slice(0, 32767),
    );
  for (const [name, rows] of groups) {
    const n = links.length + 1,
      path = "worksheets/sheet" + n + ".xml";
    links.push(["worksheet", path]);
    types += `<Override PartName="/xl/${path}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>`;
    sheets += `<sheet name="${xml(name)}" sheetId="${n}" r:id="rId${n}"/>`;
    const data = rows
      .map(
        (r, j) =>
          '<row r="' +
          (j + 1) +
          '">' +
          r
            .map(
              (x, k) =>
                `<c r="${String.fromCharCode(65 + k)}${j + 1}" t="inlineStr"><is><t xml:space="preserve">${xml(x)}</t></is></c>`,
            )
            .join("") +
          "</row>",
      )
      .join("");
    files["xl/" + path] =
      `<worksheet xmlns="${ns}"><sheetViews><sheetView workbookViewId="0"><pane xSplit="1" ySplit="1" topLeftCell="B2" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="35" customWidth="1"/><col min="2" max="26" width="24" customWidth="1"/></cols><sheetData>${data}</sheetData><autoFilter ref="A1:${String.fromCharCode(64 + rows[0].length)}${rows.length}"/></worksheet>`;
  }
  files["xl/workbook.xml"] =
    `<workbook xmlns="${ns}" xmlns:r="${rel}"><sheets>${sheets}</sheets></workbook>`;
  files["xl/_rels/workbook.xml.rels"] = relationships(links);
  files["[Content_Types].xml"] =
    `<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>${types}</Types>`;
  return zipped(files);
}
function report(ds) {
  const all = reportRows(ds),
    names = [...all.keys()];
  modal(
    `<h2>导出硬件 · ${ds.length} 台</h2><label>范围</label><select id="scope9"><option value="">全部分类</option>${names.map((n) => `<option>${esc(n)}</option>`).join("")}</select><label>格式</label><select id="fmt9"><option value="xlsx">Excel 工作簿</option><option value="csv">CSV</option><option value="html">离线 HTML</option><option value="json">JSON</option><option value="zip">原始采集 ZIP</option></select><p>全部分类的 JSON 和原始 ZIP 包含设备标识及采集命令输出，请妥善保管。空缺项以 — 表示。</p><button id="save" class="primary">导出</button>`,
  );
  $("fmt9").onchange = () => {
    $("scope9").disabled = $("fmt9").value === "zip";
  };
  $("save").onclick = safe(() => {
    const fmt = $("fmt9").value,
      key = $("scope9").value,
      groups = key ? new Map([[key, all.get(key)]]) : all;
    const file =
      "PXE-" +
      (key && fmt !== "zip" ? key : "Hardware") +
      "-" +
      ds.length +
      "." +
      fmt;
    const raw = ds.map((d) => ({
      id: d.id,
      ip: d.ip,
      serial: d.serial,
      inventory: obj(d.inventory),
    }));
    let body;
    if (fmt === "xlsx") body = xlsx(groups);
    if (fmt === "csv")
      body =
        "\uFEFF" +
        [...groups]
          .map(([name, rows]) =>
            rows
              .map((row) => [name, ...row].map(csvCell).join(","))
              .join("\r\n"),
          )
          .join("\r\n\r\n");
    if (fmt === "html")
      body =
        '<!DOCTYPE html><meta charset="utf-8"><title>PXE 硬件报告</title><style>body{font:14px system-ui;color:#233952;margin:24px}table{border-collapse:collapse}th,td{border:1px solid #ccd5dd;padding:6px 10px}th{background:#edf3f9}tr:nth-child(even){background:#f6f8fa}</style><h1>硬件清单</h1>' +
        [...groups]
          .map(
            ([n, [cols, ...rows]]) =>
              "<h2>" +
              esc(n) +
              "</h2>" +
              table(
                cols.map(esc),
                rows.map((r) => tr(r.map((x) => esc(clean(x))))),
              ),
          )
          .join("");
    if (fmt === "json")
      body = JSON.stringify(
        { groups: Object.fromEntries(groups), raw: key ? undefined : raw },
        null,
        2,
      );
    if (fmt === "zip")
      body = zipped(
        Object.fromEntries(
          raw.map((r, n) => [
            "device-" + (n + 1) + ".json",
            JSON.stringify(r, null, 2),
          ]),
        ),
      );
    downloadFile(
      file,
      body,
      {
        csv: "text/csv;charset=utf-8",
        html: "text/html;charset=utf-8",
        json: "application/json",
        zip: "application/zip",
        xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      }[fmt],
    );
    $("modal").close();
  });
}
const rfState = {
  disabled: "已关闭 Redfish 采集",
  suma_no_usb: "曙光 · 未发现 USB 网卡或标准 Redfish 网络描述。请核对 BIOS 主机接口，未向业务网发送请求",
  suma_no_link: "曙光 · USB 网卡没有到示例地址的独立链路，请核对实际接口地址",
  no_descriptor: "未发现 Type 42 USB Redfish 描述",
  no_usb: "未匹配到 USB 网卡",
  ambiguous: "多个候选，未配置",
  unsupported: "地址、VLAN 或接口模式不支持",
  unconfigured: "未生成内部网卡配置",
  bad_root: "服务入口异常",
  pair: "已发现服务，等待设备授权",
  blocked: "认证失败，已暂停",
  login_error: "会话创建失败",
  partial: "部分资源缺失或超时",
  ok: "采集完成",
  error: "连接或解析错误",
};
function biosStatus(f) {
  if (!f) return "没有 Redfish 上报，请检查镜像 Agent 版本";
  const count = Object.keys(f.bios || {}).length;
  if (count) return "BMC 已读取 " + count + " 项当前 BIOS 参数";
  if (!["ok","partial"].includes(f.state)) return rfState[f.state] || "尚未完成带外采集";
  const codes = (f.bios_checks || []).filter(x => x[0] === "Bios");
  const last = codes.at(-1)?.[1] ?? f.errors?.find(x => x[0] === "Bios")?.[1];
  return ({
    0:"BIOS 请求超时或响应解析失败",
    200:"BIOS 资源未返回可显示的当前属性",
    401:"BMC 会话无效，请检查 Redfish 授权",
    403:"BMC 拒绝读取 BIOS，请检查账号权限",
    404:"BMC 未提供标准 BIOS 资源，可能需要厂商接口",
  })[last] || (last ? "BIOS 请求返回 HTTP " + last : "未发现可读取的系统 BIOS 资源");
}
function rfGroups(f, r, add) {
  if (!f) return;
  add(
    "Redfish 诊断",
    ["项目", "值"],
    [
      ["状态", rfState[f.state] || "未知"],
      ["BIOS 采集", biosStatus(f)],
      ["BIOS 来源", {suma:"曙光 V1.3 · Systems/1/Bios", inline:"内嵌属性", standard:"标准路径", link:"BMC 链接"}[f.bios_source]],
      ["BIOS 请求", f.bios_checks?.map(x=>x.join(" ")).join(", ")],
      ["机型适配", f.adapter],
      ["手册示例地址", f.candidate],
      ["示例地址路由", f.candidate && ((f.candidate_dev || "无路由") + (f.via_gateway ? " · 经网关，已跳过" : ""))],
      ["HostInterface 类型",f.host_type],
      ["HostInterface 启用",typeof f.host_enabled === "boolean" ? (f.host_enabled ? "是":"否") : ""],
      ["USB 描述数", f.type42],
      ["USB 网卡 VID:PID", f.usb?.join(", ")],
      ["接口", f.name],
      ["地址配置", { 1: "静态", 2: "DHCP", 3: "已有 USB 本地链路" }[f.mode]],
      ["服务地址", f.service && f.service + ":" + f.port],
      ["BMC SHA-256", f.pin],
      ["HTTP", f.http],
      ["异常", f.error],
      ["资源问题", f.errors?.map((x) => x.join(" ")).join(", ")],
    ],
  );
  add("Redfish BIOS", ["属性", "当前值"], Object.entries(f.bios || {}));
  if (Object.keys(f.bios_sd || {}).length)
    add("Redfish BIOS SD", ["属性", "SD 设置资源"], Object.entries(f.bios_sd));
  if (Object.keys(f.bios_settings || {}).length)
    add("Redfish BIOS 设置区", ["属性", "设置区值（可能尚未生效）"], Object.entries(f.bios_settings));
  const rows = arr(f.items);
  add(
    "Redfish 硬盘",
    ["盘位", "型号", "SN", "固件", "健康", "StorCLI 控制器 / 槽位"],
    rows
      .filter((x) => x.group === "Drives")
      .map((x) => {
        const matches = r.pd.filter((p) => p[5] && p[5] === x.SerialNumber);
        return [
          x.ServiceLabel,
          x.Model,
          x.SerialNumber,
          x.FirmwareVersion || x.Version,
          x.Health,
          matches.length === 1 &&
          rows.filter(
            (y) => y.group === "Drives" && y.SerialNumber === x.SerialNumber,
          ).length === 1
            ? matches[0][0] + " / " + matches[0][1]
            : "未匹配",
        ];
      }),
  );
  for (const [name, types] of [
    ["固件", ["FirmwareInventory", "Managers"]],
    [
      "电源与散热",
      [
        "PowerSupplies",
        "PowerControl",
        "Fans",
        "Temperatures",
        "Sensors",
        "Power",
        "Thermal",
      ],
    ],
    ["事件", ["Entries"]],
    ["硬件", null],
  ]) {
    const list = rows.filter((x) =>
      types
        ? types.includes(x.group)
        : ![
            "FirmwareInventory",
            "Managers",
            "PowerSupplies",
            "PowerControl",
            "Fans",
            "Temperatures",
            "Sensors",
            "Power",
            "Thermal",
            "Entries",
          ].includes(x.group),
    );
    if (list.length)
      add(
        "Redfish " + name,
        ["类型", "名称", "详情"],
        list.map(({ group, Name, ...fields }) => [
          group,
          Name,
          Object.entries(fields)
            .map(([k, v]) => k + "=" + v)
            .join(" · "),
        ]),
      );
  }
}
