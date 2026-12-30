/* Inspection Report UI, BIOS Golden Baseline Manager & Standalone HTML Exporter
 * Scoped to adapted models: 中科可控 R6240H0 & 曙光 H620-G30
 */

const INSP_REPORT_CSS = `:root{
  --insp-bg:#f8f9fa;--insp-card:#fff;--insp-pri:#2563eb;--insp-pri-d:#1e40af;
  --insp-txt:#1f2937;--insp-mu:#6b7280;--insp-bd:#e5e7eb;
  --insp-gn:#16a34a;--insp-yl:#d97706;--insp-rd:#dc2626;
  --insp-sh:0 1px 2px rgba(0,0,0,.05);--insp-r:5px;
}
.insp-report{font:12.5px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,"Microsoft YaHei UI","Noto Sans CJK SC",sans-serif;background:var(--insp-bg);color:var(--insp-txt)}
.insp-banner{background:#dbeafe;color:#1e40af;padding:10px 18px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;border-bottom:1px solid #bfdbfe}
.insp-banner h1,.insp-banner h2{margin:0;font-size:15px;color:#1e40af;font-weight:600;background:none;border:0;padding:0}
.insp-banner-sub{font-size:12px;color:#1e3a8a;margin-top:2px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.insp-actions{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.insp-nav{position:sticky;top:0;z-index:20;background:#fff;border-bottom:1px solid var(--insp-bd);padding:0 16px;display:flex;align-items:center;gap:2px;flex-wrap:wrap;box-shadow:var(--insp-sh)}
.insp-nav button,.insp-nav a{width:auto;flex:0 0 auto;white-space:nowrap;padding:7px 11px;text-decoration:none;color:var(--insp-txt);font-size:12px;background:transparent;border:0;border-bottom:2px solid transparent;border-radius:0;min-height:0;cursor:pointer;font-weight:500}
.insp-nav button:hover,.insp-nav a:hover,.insp-nav button.active,.insp-nav a.active{color:var(--insp-pri);border-bottom-color:var(--insp-pri);background:#eff6ff}
.insp-body{padding:14px 18px 28px;max-width:1320px;margin:0 auto}
.insp-sec{margin-bottom:18px;scroll-margin-top:44px}
.insp-sec h3{font-size:14px;margin:10px 0 7px;padding-bottom:4px;color:var(--insp-pri-d);border-bottom:2px solid var(--insp-pri);display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.insp-sec h4{font-size:12.5px;margin:9px 0 5px;color:var(--insp-pri-d);font-weight:700}
.insp-sec h5{font-size:12px;margin:7px 0 4px;color:var(--insp-txt);font-weight:600}
.insp-mu{color:var(--insp-mu);font-weight:normal;font-size:11px}
.insp-sub{background:#eef2ff;border:1px solid #c7d2fe;border-left:3px solid var(--insp-pri);border-radius:var(--insp-r);padding:8px 12px;margin:6px 0;color:#1e293b}
.insp-warn{background:#fffbeb;border:1px solid #fde68a;border-left:3px solid var(--insp-yl);border-radius:var(--insp-r);padding:8px 12px;margin:6px 0;color:#92400e}
.insp-alert{background:#fef2f2;border:1px solid #fecaca;border-left:3px solid var(--insp-rd);border-radius:var(--insp-r);padding:8px 12px;margin:6px 0;color:#991b1b}
.insp-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:6px}
.insp-grid.sm{grid-template-columns:repeat(auto-fill,minmax(152px,1fr))}
.insp-grid.bios-grid{grid-template-columns:repeat(auto-fill,minmax(225px,1fr))}
.insp-card{background:var(--insp-card);border:1px solid var(--insp-bd);border-radius:var(--insp-r);padding:6px 9px;box-shadow:var(--insp-sh);min-width:0}
.insp-card.key-card{border-color:#bfdbfe;background:#f8fbff}
.insp-card.diff-card{border-color:#f59e0b;background:#fffbeb;box-shadow:0 0 0 1px #fde68a}
.insp-cl{font-size:10.5px;color:var(--insp-mu);margin-bottom:2px;word-break:break-all;display:flex;justify-content:space-between;gap:4px;align-items:baseline}
.insp-zh{font-size:11.5px;color:#1e3a8a;font-weight:600;margin-bottom:1px}
.insp-cv{font-size:12px;font-weight:600;word-break:break-all;color:var(--insp-txt);display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.insp-meta{font-size:10.5px;color:var(--insp-mu);margin-top:3px;word-break:break-all}
.insp-scroll{overflow-x:auto;margin-bottom:7px;border-radius:var(--insp-r);box-shadow:var(--insp-sh);border:1px solid var(--insp-bd);background:var(--insp-card)}
table.insp-dt{width:100%;border-collapse:collapse;font-size:11.5px;background:var(--insp-card)}
table.insp-dt th{position:static;background:#eef2ff;padding:6px 8px;text-align:left;font-weight:600;border-bottom:1px solid var(--insp-bd);border-right:0;white-space:nowrap;color:var(--insp-pri-d);height:auto}
table.insp-dt td{padding:5px 8px;border-bottom:1px solid var(--insp-bd);border-right:0;white-space:nowrap;color:var(--insp-txt);height:auto;max-width:none}
table.insp-dt td.wrap{white-space:normal;min-width:180px;max-width:420px}
table.insp-dt tr:last-child td{border-bottom:0}
table.insp-dt tbody tr:hover td{background:#f1f5f9}
table.insp-dt tr.diff-row td{background:#fffbeb}
.insp-report code{font:11px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:#f3f4f6;padding:1px 4px;border-radius:3px;color:#111827}
.bdg{display:inline-block;padding:1px 7px;border-radius:9px;font-size:10.5px;font-weight:600;line-height:1.4;white-space:nowrap}
.bdg-gn{background:#dcfce7;color:var(--insp-gn)}
.bdg-rd{background:#fee2e2;color:var(--insp-rd)}
.bdg-yl{background:#fef3c7;color:var(--insp-yl)}
.bdg-bl{background:#dbeafe;color:var(--insp-pri-d)}
.bdg-gy{background:#f3f4f6;color:#4b5563}
.bios-bar{background:#fff;border:1px solid var(--insp-bd);border-radius:var(--insp-r);padding:8px 10px;margin-bottom:8px;display:flex;flex-direction:column;gap:7px;box-shadow:var(--insp-sh)}
.bios-bar-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.bios-bar input[type=search],.bios-bar input[type=text]{min-width:210px;padding:4px 8px;font-size:12px}
.bios-bar select{padding:3px 7px;font-size:12px}
.bios-bar label{margin:0;display:inline-flex;align-items:center;gap:4px;font-size:12px;cursor:pointer}
.bios-cats{display:flex;gap:4px;flex-wrap:wrap}
.bios-cats button{font-size:11.5px;padding:2px 8px;min-height:23px;border-radius:11px;border:1px solid #d1d5db;background:#f9fafb}
.bios-cats button.active{background:#2563eb;color:#fff;border-color:#2563eb}
.insp-page-break{page-break-after:always;break-after:page}
@page{size:A4 landscape;margin:10mm}
@media print{
  body,.insp-report{background:#fff!important;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .insp-nav,.insp-actions,.bios-bar,.no-print,.insp-pxe-ip{display:none!important}
  .insp-body{max-width:none;padding:8px 4px}
  .insp-scroll{overflow:visible!important;box-shadow:none}
  table.insp-dt{font-size:10px}
  table.insp-dt th,table.insp-dt td{white-space:normal;word-break:break-word;padding:4px 6px}
  .insp-card,table.insp-dt tr{break-inside:avoid}
  .insp-sec h3,.insp-sec h4,.insp-sec h5{break-after:avoid}
}`;

// Client-side fallback classifier for BIOS keys (mirrors agent/profiles.py HYGON_AMI_KEY_BIOS)
const CLIENT_KEY_BIOS = [
  ["smt", "SMT 超线程控制", "处理器与海光 CBS", ["smtcontrol", "smtmode", "cbscpusmtctrl", "cbscmncpugensmten", "smt"]],
  ["cpb", "核心性能加速 (CPB/Turbo)", "处理器与海光 CBS", ["coreperformanceboost", "cbscmncoreperformanceboost", "turbomode"]],
  ["cstate", "全局 C-State 节能控制", "处理器与海光 CBS", ["globalcstatecontrol", "cbscmncpuglobalcstatectrl", "cpucc6state", "cstate"]],
  ["determinism", "性能/功耗确定性策略", "处理器与海光 CBS", ["determinismslider", "cbscmndeterminismslider", "determinismcontrol"]],
  ["ctdp", "可配置热设计功耗 (cTDP)", "处理器与海光 CBS", ["ctdpcontrol", "cbscmnctdpcontrol", "cbsctdpvalue"]],
  ["smee", "内存加密 (SME / SMEE)", "处理器与海光 CBS", ["smeecontrol", "cbscmnsmeecontrol", "smecontrol", "sevcontrol", "cbscmnsevesasidspacelimit"]],
  ["numa", "NUMA 模式 / NPS 节点划分", "内存与交织", ["numamode", "numanodespersocket", "cbsdfcmndramnps", "nps"]],
  ["mem_clock", "内存工作频率", "内存与交织", ["memoryclockspeed", "cbscmnmemspd", "dramfrequency", "memclockspeed"]],
  ["mem_interleave", "内存通道/Bank 交织", "内存与交织", ["memoryinterleaving", "cbscmnmemoryinterleaving", "channelinterleaving", "bankinterleaving"]],
  ["iommu", "IOMMU 硬件虚拟化直通", "PCIe 与虚拟化 IO", ["iommu", "cbscmniommu", "cbscmngnbnbiommu"]],
  ["sriov", "SR-IOV 单根虚拟化支持", "PCIe 与虚拟化 IO", ["sriovsupport", "pciesriov", "sriov"]],
  ["above4g", "Above 4G Decoding (64位 BAR)", "PCIe 与虚拟化 IO", ["above4gdecoding", "pci64bitresourcesupport"]],
  ["nvme_boot", "NVMe 启动支持", "存储与 SATA/NVMe", ["nvmeboot", "nvmedevicesupport"]],
  ["sata_mode", "板载 SATA 模式", "存储与 SATA/NVMe", ["onchipsatatype", "satamode", "onchipsatachannel"]],
  ["pxe_ipv4", "IPv4 PXE 网络启动", "网络与 PXE 启动", ["ipv4pxesupport", "pxeipv4support", "networkstack", "uefinetworkstack"]],
  ["pxe_ipv6", "IPv6 PXE 网络启动", "网络与 PXE 启动", ["ipv6pxesupport", "pxeipv6support"]],
  ["boot_mode", "启动模式过滤 / CSM", "安全与启动", ["bootoptionfilter", "bootmodeselect", "bootmode", "csmsupport"]],
  ["secure_boot", "Secure Boot 安全启动", "安全与启动", ["secureboot", "securebootenable"]],
  ["quiet_boot", "Quiet Boot 静默启动", "安全与启动", ["quietboot"]],
  ["ac_loss", "断电恢复策略 (AC Power Loss)", "带外串口与电源", ["restoreonacpowerloss", "acpowerloss", "restoreacpowerloss", "stateafterg3"]],
  ["serial_redirect", "SOL 串口控制台重定向", "带外串口与电源", ["consoleredirectionnormal", "consoleredirection", "serialportconsoleredirection", "serialport"]],
];

const CLIENT_KEY_MAP = (() => {
  const m = new Map();
  for (const [id, zh, cat, aliases] of CLIENT_KEY_BIOS) {
    for (const a of aliases) m.set(a.replace(/[^a-z0-9]/g, ""), { key_id: id, zh_label: zh, category: cat, is_key: true });
  }
  return m;
})();

const asObj = (x) => {
  if (x && typeof x === "object" && !Array.isArray(x)) return x;
  if (typeof x === "string") return obj(x);
  return {};
};

function normBiosKey(s) {
  return String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");
}

function classifyBiosClient(key, mapStr = "", help = "") {
  for (const c of [key, mapStr]) {
    const nk = normBiosKey(c);
    if (nk && CLIENT_KEY_MAP.has(nk)) return CLIENT_KEY_MAP.get(nk);
  }
  const b = `${key} ${mapStr} ${help}`.toLowerCase();
  let category = "其他固件项";
  if (/pxe|network stack|ipv4|ipv6|http boot|vlan/.test(b)) category = "网络与 PXE 启动";
  else if (/dram|dimm|ddr|memory|interleav|numa|nps|ecc|rcd|scrub/.test(b)) category = "内存与交织";
  else if (/pcie|pci |iommu|sr-iov|sriov|4g|aspm|link training|riser/.test(b)) category = "PCIe 与虚拟化 IO";
  else if (/sata|nvme|ahci|raid|esata|xhci|ehci|usb|sdmode/.test(b)) category = "存储与 SATA/NVMe";
  else if (/secureboot|secure boot|csm|quietboot|quiet boot|bootup|boot |setup0|locktime/.test(b)) category = "安全与启动";
  else if (/uart|serial|console|bmc|ipmi|watchdog|acpower|ac power|smbios|event log/.test(b)) category = "带外串口与电源";
  else if (/cpu|cbs|core|smt|c-state|cstate|boost|tdp|sev|sme|prefetch|tlb/.test(b)) category = "处理器与海光 CBS";
  return { key_id: "", zh_label: "", category, is_key: false };
}

function detectDeviceProfile(i) {
  if (!i) return null;
  if (i.profile_id === "suma-r6240h0") return { id: "suma-r6240h0", name: i.profile_name || "中科可控 R6240H0" };
  if (i.profile_id === "sugon-h620-g30") return { id: "sugon-h620-g30", name: i.profile_name || "曙光 H620-G30" };
  if (i.inspection_supported === false) return null;
  const m = `${i.model || ""} ${i.system?.board_name || ""}`.toUpperCase().replace(/_/g, "-");
  if (m.includes("R6240H0")) return { id: "suma-r6240h0", name: "中科可控 R6240H0" };
  if (m.includes("H620-G30") || m.replace(/-/g, "").includes("H620G30")) return { id: "sugon-h620-g30", name: "曙光 H620-G30" };
  return null;
}

function modelTagHtml(i) {
  const p = detectDeviceProfile(i);
  if (p) return `<span class="bdg bdg-bl" title="已启用专属硬件与 SCELNX 采集配置">${esc(p.name)}</span>`;
  const raw = clean(i?.model);
  return `<span class="bdg bdg-gy" title="当前后端仅对中科可控 R6240H0、曙光 H620-G30 启用硬件参数抓取">${esc(raw)} · 未适配</span>`;
}

function statusBdg(val) {
  const s = clean(val);
  if (s === "—") return "—";
  if (/^(ok|enabled|enable|optimal|optl|onl|online|linkup|up|true|on|开启|通过|正常|在线|就绪)$/i.test(s))
    return `<span class="bdg bdg-gn">${esc(s)}</span>`;
  if (/^(disabled|disable|nolink|down|false|off|关闭|未绑定|离线)$/i.test(s))
    return `<span class="bdg bdg-rd">${esc(s)}</span>`;
  if (/^(degraded|dgrd|warning|rebuild|rebuilding|partial|部分缺失|告警)$/i.test(s))
    return `<span class="bdg bdg-yl">${esc(s)}</span>`;
  if (/^(failed|fault|critical|error|异常|故障|bad)$/i.test(s))
    return `<span class="bdg bdg-rd">${esc(s)}</span>`;
  return esc(s);
}

const inspCard = (label, valueHtml, cls = "", extra = "") =>
  `<div class="insp-card${cls ? " " + cls : ""}">${extra}<div class="insp-cl" title="${esc(label)}"><span>${esc(label)}</span></div><div class="insp-cv">${valueHtml}</div></div>`;

function inspTable(cols, rows) {
  if (!rows.length) return `<p class="insp-mu" style="padding:6px 2px">暂无采集记录。</p>`;
  return (
    `<div class="insp-scroll"><table class="insp-dt"><thead><tr>` +
    cols.map((c) => `<th>${esc(c)}</th>`).join("") +
    `</tr></thead><tbody>` +
    rows
      .map((r) => {
        const rowCls = r._cls ? ` class="${r._cls}"` : "";
        const cells = Array.isArray(r) ? r : r.cells;
        return (
          `<tr${rowCls}>` +
          cells
            .map((cell) =>
              typeof cell === "object" && cell !== null && "html" in cell
                ? `<td${cell.wrap ? ' class="wrap"' : ""}>${cell.html}</td>`
                : `<td>${cell}</td>`
            )
            .join("") +
          `</tr>`
        );
      })
      .join("") +
    `</tbody></table></div>`
  );
}

function buildCpuSockets(i) {
  if (Array.isArray(i.cpu_sockets) && i.cpu_sockets.length) return i.cpu_sockets;
  const cpuKv = fields(commandText(i.cpu));
  const dmiBlocks = commandText(i.processor)
    .split(/\n(?=Handle )/)
    .map(fields)
    .filter((r) => r["Socket Designation"] && !/Unpopulated/i.test(r.Status || ""));
  if (dmiBlocks.length) {
    return dmiBlocks.map((b, idx) => ({
      id: "CPU" + idx,
      socket: b["Socket Designation"],
      health: /Enabled/i.test(b.Status || "Enabled") ? "OK" : b.Status,
      model: b.Version || cpuKv["Model name"] || "—",
      manufacturer: b.Manufacturer || cpuKv["Vendor ID"] || "—",
      architecture: cpuKv.Architecture || i.arch || "—",
      instruction_set: (cpuKv.Architecture || i.arch) === "x86_64" ? "x86-64" : cpuKv.Architecture || "—",
      total_cores: b["Core Count"] || cpuKv["Core(s) per socket"] || "—",
      total_threads: b["Thread Count"] || "—",
      current_cores: b["Core Enabled"] || b["Core Count"] || "—",
      frequency_mhz: (b["Current Speed"] || "").replace(/\s*MHz/i, "") || cpuKv["CPU MHz"] || "—",
      max_speed_mhz: (b["Max Speed"] || "").replace(/\s*MHz/i, "") || cpuKv["CPU max MHz"] || "—",
      system_clock_mhz: (b["External Clock"] || "").replace(/\s*MHz/i, "") || "—",
      l1_cache_kib: "—",
      l2_cache_kib: "—",
      l3_cache_kib: "—",
      family_model_step: cpuKv["CPU family"] ? `${cpuKv["CPU family"]}/${cpuKv.Model || "—"}/${cpuKv.Stepping || "—"}` : "—",
      ident_registers: (b.ID || "").replace(/\s+/g, "-") || "—",
      state: /Enabled/i.test(b.Status || "Enabled") ? "Enabled" : b.Status || "—",
    }));
  }
  if (cpuKv["Model name"] || cpuKv.Architecture) {
    return [
      {
        id: "CPU0",
        socket: "Socket 0",
        health: "OK",
        model: cpuKv["Model name"] || "—",
        manufacturer: cpuKv["Vendor ID"] || "—",
        architecture: cpuKv.Architecture || i.arch || "—",
        instruction_set: "x86-64",
        total_cores: cpuKv["Core(s) per socket"] || cpuKv["CPU(s)"] || "—",
        total_threads: cpuKv["CPU(s)"] || "—",
        current_cores: cpuKv["Core(s) per socket"] || "—",
        frequency_mhz: cpuKv["CPU MHz"] || "—",
        max_speed_mhz: cpuKv["CPU max MHz"] || "—",
        system_clock_mhz: "—",
        l1_cache_kib: "—",
        l2_cache_kib: "—",
        l3_cache_kib: "—",
        family_model_step: "—",
        ident_registers: "—",
        state: "Enabled",
      },
    ];
  }
  return [];
}

function parseDimmTotalGiB(memList) {
  let totalMiB = 0;
  for (const m of memList) {
    const match = String(m.Size || "").match(/(\d+)\s*(MB|MiB|GB|GiB)/i);
    if (!match) continue;
    const n = Number(match[1]);
    totalMiB += /^g/i.test(match[2]) ? n * 1024 : n;
  }
  return totalMiB ? Math.round(totalMiB / 1024) : 0;
}

function parseBootSeqClient(val) {
  const s = String(val || "").trim();
  if ((s.match(/;/g) || []).length < 2 || (!s.includes("UEFI:") && !s.includes("PXE"))) return null;
  return s
    .split(";")
    .map((p) => p.trim())
    .filter(Boolean)
    .map((part, idx) => {
      const m = part.match(/^(.*?),\s*(0x[0-9A-Fa-f]+)\s*,\s*(true|false)$/i);
      return m
        ? { order: idx + 1, label: m[1].trim(), boot_id: m[2], enabled: m[3].toLowerCase() === "true" }
        : { order: idx + 1, label: part, boot_id: "—", enabled: true };
    });
}

function buildNormalizedBiosItems(i) {
  const lb = i.local_bios || {};
  let bootEntries = Array.isArray(lb.boot_entries) ? [...lb.boot_entries] : [];
  if (Array.isArray(lb.items) && lb.items.length) {
    return {
      source: lb.source || "pxe-scelnx",
      status: lb.status || "",
      items: lb.items.map((it) => {
        const meta = it.category ? it : { ...it, ...classifyBiosClient(it.question || it.key, it.map_string, it.help) };
        return meta;
      }),
      bootEntries,
    };
  }
  const rawMap =
    lb.values && Object.keys(lb.values).length
      ? lb.values
      : i.redfish?.bios && Object.keys(i.redfish.bios).length
        ? i.redfish.bios
        : i.bios_params || {};
  const source =
    lb.values && Object.keys(lb.values).length
      ? lb.source || "SCELNX"
      : i.redfish?.bios && Object.keys(i.redfish.bios).length
        ? "Redfish BIOS"
        : "带内固件接口";
  const items = [];
  for (const [k, v] of Object.entries(rawMap)) {
    const seq = parseBootSeqClient(v);
    if (seq && !bootEntries.length) bootEntries = seq;
    const meta = classifyBiosClient(k);
    items.push({
      key: k,
      question: k,
      map_string: "",
      token: "",
      value: seq ? `共 ${seq.length} 个启动项（见下方启动序列）` : String(v ?? ""),
      raw_value: String(v ?? ""),
      default: "",
      options: [],
      help: "",
      non_default: false,
      is_boot_seq: Boolean(seq),
      ...meta,
    });
  }
  return { source, status: lb.status || "", items, bootEntries };
}

function formatHexMac(raw) {
  const hex = String(raw || "").trim().replace(/^0x/i, "").replace(/[^0-9a-fA-F]/g, "");
  if (hex.length !== 12) return "";
  return hex.toUpperCase().match(/.{2}/g).join(":");
}

function buildNicAdapters(i) {
  const nics = arr(i.network);
  const addresses = arr(i.addresses);
  const pciDevs = arr(i.pci_devices);
  const pciLines = (commandText(i.pci) || "").split("\n");
  const vendorRecords = arr(i.nic_vendor);

  const lspciFor = (bdf) =>
    pciLines
      .find((l) => bdf && (l.startsWith(bdf + " ") || (bdf.startsWith("0000:") && l.startsWith(bdf.slice(5) + " "))))
      ?.split(": ")
      .slice(1)
      .join(": ") || "";

  const vendorFieldsFor = (bdf) => {
    const vRecs = vendorRecords.filter((r) => r && r.pci === bdf);
    const exact = {};
    const lower = {};
    for (const r of vRecs) {
      for (const pair of arr(r.fields)) {
        if (Array.isArray(pair) && pair.length >= 2) {
          const k = String(pair[0]).trim();
          const v = String(pair[1]).trim();
          exact[k] = v;
          lower[k.toLowerCase()] = v;
        }
      }
    }
    return { exact, lower, tools: [...new Set(vRecs.map((r) => r.tool).filter(Boolean))] };
  };

  const detectVendorName = (pci, lspciDesc, drv = "") => {
    const blob = `${pci.vendor || ""} ${lspciDesc} ${drv}`;
    if (/15b3|mellanox|nvidia/i.test(blob)) return "Mellanox / NVIDIA";
    if (/8088|wangxun|ngbe|txgbe/i.test(blob)) return "网迅 (Wangxun)";
    if (/8086|intel/i.test(blob)) return "Intel Corporation";
    if (/14e4|broadcom/i.test(blob)) return "Broadcom";
    if (/19e5|huawei|hinic/i.test(blob)) return "Huawei";
    if (/10ec|realtek/i.test(blob)) return "Realtek";
    return lspciDesc ? lspciDesc.split(" ")[0] : "—";
  };

  const buildBaselineModelKey = (vLower, lspciDesc, drv = "", fallback = "") => {
    const cleanDesc = String(lspciDesc || "")
      .replace(/\s*\(rev [0-9a-fA-F]+\)\s*$/, "")
      .replace(/^Ethernet controller:\s*/i, "")
      .trim();
    const m = (vLower["part number"] || vLower["device type"] || cleanDesc || vLower.image_name || drv || fallback || "").replace(/\s+/g, " ").trim();
    if (drv && m && !m.toLowerCase().includes(drv.toLowerCase()) && m.length < 48) {
      return `${m} (${drv})`;
    }
    return m;
  };

  // Group ports by PCI root slot or bus prefix (e.g. 0000:21:00.0 & 0000:21:00.1 -> 0000:21:00)
  const groups = new Map();
  const coveredBdfs = new Set();

  const ensureGroup = (busKey, bdf, pci, lspciDesc, vf, drvName, drvFull, etFw, fallbackName) => {
    const vLower = vf.lower;
    const fw = vLower["fw version"] || vLower["firmware version"] || etFw || "";
    const psid = vLower.psid || vLower["sn in vpd"] || vLower.sn || "";
    const bKey = buildBaselineModelKey(vLower, lspciDesc, drvName, fallbackName);
    const modelStr = vLower["part number"] || vLower["device type"] || lspciDesc || vLower.image_name || drvName || "—";
    if (!groups.has(busKey)) {
      groups.set(busKey, {
        key: busKey,
        baselineKey: bKey,
        name: pci.slot ? `Slot_${pci.slot} (${busKey})` : bdf ? `PCI_${busKey}` : fallbackName,
        vendor: detectVendorName(pci, lspciDesc, drvName),
        model: modelStr,
        firmware: fw || "—",
        driver: drvFull || "未绑定",
        unbound: !drvFull,
        psid: psid || "—",
        link_cap:
          pci.current_link_speed && pci.current_link_width
            ? `${pci.current_link_speed} x${pci.current_link_width}`
            : "—",
        bdf: bdf || "—",
        ports: [],
      });
    } else {
      const g = groups.get(busKey);
      if ((!g.firmware || g.firmware === "—") && fw) g.firmware = fw;
      if ((!g.psid || g.psid === "—") && psid) g.psid = psid;
      if (!g.baselineKey && bKey) g.baselineKey = bKey;
    }
    return groups.get(busKey);
  };

  for (const n of nics) {
    const et = fields(commandText(n.driver_firmware));
    const bdf = (et["bus-info"] || i.links?.[n.name]?.bus || "").trim();
    if (bdf) coveredBdfs.add(bdf);
    const busKey = bdf ? bdf.replace(/\.[0-7]$/, "") : "net-" + n.name;
    const pci = pciDevs.find((p) => p.bdf === bdf) || {};
    const lspciDesc = lspciFor(bdf);
    const vf = vendorFieldsFor(bdf);
    const drvName = (et.driver || pci.driver || "").trim();
    const drvFull = [et.driver, et.version].filter(Boolean).join(" ") || pci.driver || "";
    const g = ensureGroup(busKey, bdf, pci, lspciDesc, vf, drvName, drvFull, et["firmware-version"], n.name);

    const ips = arr(addresses.find((a) => a.ifname === n.name)?.addr_info)
      .map((a) => a.local + "/" + a.prefixlen)
      .join(", ");
    const vExact = vf.exact;
    const vLower = vf.lower;
    const modInfo = [
      vExact["Vendor Name"] || vExact["Module Vendor"] || vLower.image_name,
      vExact["Vendor Part Number"] || vExact["Module PN"],
      vLower.temperature ? `Temp: ${vLower.temperature.split(",")[0]}°C` : "",
      vExact["Rx Power Current"] || vExact["Tx Power Current"]
        ? `Rx/Tx: ${vExact["Rx Power Current"] || "—"} / ${vExact["Tx Power Current"] || "—"}`
        : "",
    ]
      .filter(Boolean)
      .join(" | ");

    g.ports.push({
      ifname: n.name,
      mac: (n.mac || "—").toUpperCase(),
      perm_mac: commandText(i.links?.[n.name]?.permanent).replace(/^Permanent address:\s*/i, "").trim().toUpperCase(),
      state: n.state || "—",
      speed: Number(n.speed) > 0 ? n.speed + " Mb/s" : "—",
      ips: ips || "—",
      bdf: bdf || "—",
      module: modInfo || "—",
    });
  }

  // Also include unbound PCIe Ethernet controllers (class 0x02*) and vendor-scraped NICs (e.g. Wangxun wxtool)
  const extraBdfs = [
    ...new Set([
      ...pciDevs
        .filter((p) => p?.bdf && !coveredBdfs.has(p.bdf) && String(p.class || "").toLowerCase().startsWith("0x02"))
        .map((p) => p.bdf),
      ...vendorRecords.map((r) => r?.pci).filter((bdf) => bdf && !coveredBdfs.has(bdf)),
    ]),
  ].sort();

  for (const bdf of extraBdfs) {
    const busKey = bdf.replace(/\.[0-7]$/, "");
    const pci = pciDevs.find((p) => p.bdf === bdf) || {};
    const lspciDesc = lspciFor(bdf);
    const vf = vendorFieldsFor(bdf);
    const drvName = (pci.driver || "").trim();
    const g = ensureGroup(busKey, bdf, pci, lspciDesc, vf, drvName, drvName, "", bdf);

    const vLower = vf.lower;
    const rawMacKey = Object.keys(vLower).find((k) => k.startsWith("mac address"));
    const wxMac = rawMacKey ? formatHexMac(vLower[rawMacKey]) : "";
    const hintDriver = /8088:1001|sp1000|rp1000|wangxun.*10g/i.test(`${pci.vendor}:${pci.device} ${lspciDesc} ${vLower.image_name || ""}`)
      ? "需加载 txgbe 驱动"
      : /8088:010|wangxun.*gigabit/i.test(`${pci.vendor}:${pci.device} ${lspciDesc}`)
        ? "需加载 ngbe 驱动"
        : "未绑定内核驱动";
    const vendorMeta = [
      vf.tools.length ? `工具: ${vf.tools.join("/")}` : "",
      vLower.image_name ? `镜像: ${vLower.image_name}` : "",
      vLower["chip status"] ? `芯片: ${vLower["chip status"]}` : "",
      vLower.temperature ? `温度: ${vLower.temperature.split(",")[0]}°C` : "",
      hintDriver,
    ]
      .filter(Boolean)
      .join(" | ");

    g.ports.push({
      ifname: "未生成网口",
      mac: wxMac || "—",
      perm_mac: wxMac || "—",
      state: drvName ? "down" : "未绑定",
      speed: "—",
      ips: "—",
      bdf,
      module: vendorMeta || "—",
    });
  }

  return [...groups.values()];
}

function decodeRaidCacheClient(cacheStr = "", readPol = "", writePol = "", ioPol = "") {
  const code = String(cacheStr || "").trim();
  const up = code.toUpperCase();
  let rp = String(readPol || "").trim();
  let wp = String(writePol || "").trim();
  let iop = String(ioPol || "").trim();
  if (!rp && up) {
    if (up.includes("NORA") || up.startsWith("NR")) rp = "NoReadAhead (NR)";
    else if (up.includes("ARA") || up.startsWith("AR")) rp = "AdaptiveReadAhead (ARA)";
    else if (up.startsWith("R")) rp = "ReadAhead (RA)";
  }
  if (!wp && up) {
    if (up.includes("AWB") || up.includes("FWB")) wp = "AlwaysWriteBack (AWB)";
    else if (up.includes("WB")) wp = "WriteBack (WB)";
    else if (up.includes("WT")) wp = "WriteThrough (WT)";
  }
  if (!iop && up) {
    if (up.endsWith("C")) iop = "CachedIO (C)";
    else if (up.endsWith("D")) iop = "DirectIO (D)";
  }
  const parts = [rp, wp, iop].filter(Boolean);
  return {
    code: code || "—",
    read_policy: rp || "—",
    write_policy: wp || "—",
    io_policy: iop || "—",
    summary: code && parts.length ? `${code} (${parts.join(" / ")})` : code || parts.join(" / ") || "—",
  };
}

function parseStorcliPropClient(reply, kind) {
  const out = {};
  const txt = commandText(reply).trim();
  if (!txt) return out;
  let raw;
  try {
    raw = JSON.parse(txt);
  } catch {
    return out;
  }
  for (const c of arr(raw?.Controllers)) {
    const st = c?.["Command Status"] || {};
    const rd = c?.["Response Data"] || {};
    const cid = st.Controller ?? rd.Basics?.Controller;
    if (cid == null) continue;
    const ckey = String(cid);
    const statusStr = String(st.Status || "");
    const descLow = String(st.Description || "").toLowerCase();
    if (kind === "fall") {
      const fcfg = rd["FOREIGN CONFIGURATION"] || rd["Foreign Configuration"];
      if (Array.isArray(fcfg) && fcfg.length) out[ckey] = `存在外部配置 (${fcfg.length} 盘)`;
      else if (statusStr === "Success" || descLow.includes("no foreign")) out[ckey] = "无";
      continue;
    }
    let val = "";
    if (Array.isArray(rd["Controller Properties"])) {
      for (const it of rd["Controller Properties"]) {
        const v = it?.Value ?? it?.Status;
        if (v != null && String(v).trim() !== "") {
          val = String(v).trim();
          break;
        }
      }
    } else if (rd["Controller Properties"] && typeof rd["Controller Properties"] === "object") {
      const first = Object.values(rd["Controller Properties"]).find((v) => v != null && String(v).trim() !== "");
      if (first != null) val = String(first).trim();
    }
    if (!val && rd && typeof rd === "object") {
      for (const [k, v] of Object.entries(rd)) {
        if (k === "Controller Properties") continue;
        if (typeof v === "string" || typeof v === "number") {
          if (String(v).trim()) {
            val = String(v).trim();
            break;
          }
        } else if (Array.isArray(v) && v[0] && typeof v[0] === "object") {
          for (const sk of ["Value", "Boot Drive", "VD", "PD", "Current Personality"]) {
            if (v[0][sk] != null && String(v[0][sk]).trim()) {
              val = sk === "VD" || sk === "PD" ? `${sk}:${v[0][sk]}` : String(v[0][sk]).trim();
              break;
            }
          }
        } else if (v && typeof v === "object") {
          for (const sk of ["Current Personality", "Boot Drive", "BootDrive", "Value", "Mode"]) {
            if (v[sk] != null && String(v[sk]).trim()) {
              val = String(v[sk]).trim();
              break;
            }
          }
        }
      }
    }
    if (!val) {
      if (kind === "bootdrive" && statusStr === "Success" && (descLow.includes("not set") || descLow.includes("no boot") || descLow.includes("none"))) {
        val = "未设置 (None)";
      } else if (statusStr === "Failure" && (descLow.includes("un-supported") || descLow.includes("unsupported") || descLow.includes("not supported"))) {
        val = "不支持";
      }
    }
    if (val) out[ckey] = val;
  }
  return out;
}

function parseRaidDetailsClient(i) {
  const raidRaw = asObj(i.raid);
  const raidProps = asObj(i.raid_props);
  const propMaps = {};
  for (const [tool, tdict] of Object.entries(raidProps)) {
    if (!tdict || typeof tdict !== "object") continue;
    propMaps[tool] = {};
    for (const [kind, rep] of Object.entries(tdict)) {
      propMaps[tool][kind] = parseStorcliPropClient(rep, kind);
    }
  }
  const ctrlCfg = new Map();
  const vdMeta = new Map();

  for (const [key, res] of Object.entries(raidRaw)) {
    if (/^(ssacli|arcconf)$/.test(key)) continue;
    let raw;
    try {
      raw = JSON.parse(commandText(res));
    } catch {
      continue;
    }
    const toolBase = key.split("_")[0];
    const tPmap = propMaps[toolBase] || {};
    for (const c of arr(raw?.Controllers)) {
      const st = c?.["Command Status"] || {};
      const rd = c?.["Response Data"] || {};
      const cid = st.Controller ?? rd.Basics?.Controller;
      if (cid == null || st.Status === "Failure") continue;
      const cidStr = String(cid);
      const shortCtrl = `/c${cidStr}`;
      const label = `${toolBase} ${shortCtrl}`;
      if (!ctrlCfg.has(label)) {
        ctrlCfg.set(label, { key: label, ctrl: shortCtrl });
      }
      const entry = ctrlCfg.get(label);
      const setIf = (f, v) => {
        const s = v != null ? String(v).trim() : "";
        if (s && !entry[f]) entry[f] = s;
      };
      const basics = rd.Basics || {};
      const ver = rd.Version || {};
      const statusBlk = rd.Status || {};
      const defaults = rd.Defaults || {};
      const bootBlk = rd.Boot || {};
      const policies = rd.Policies || {};
      const sched = rd["Scheduled Tasks"] || {};
      const autocfg = rd["AutoConfig Information"] || {};
      const secBoot = rd["Secure Boot"] || {};
      const hwcfg = rd.HwCfg || {};
      const cvList = arr(rd.Cachevault_Info);

      setIf("bios_version", ver["Bios Version"]);
      setIf("nvdata_version", ver["NVDATA Version"]);
      setIf("personality", tPmap.personality?.[cidStr] || statusBlk["Current Personality"] || basics["Current Personality"]);
      setIf("bootdrive", tPmap.bootdrive?.[cidStr]);
      setIf("fdo", tPmap.fdo?.[cidStr]);
      setIf("jbod", tPmap.jbod?.[cidStr]);
      setIf("foreign_auto_import", tPmap.foreignautoimport?.[cidStr] || defaults["Auto Enhanced Import"]);
      setIf("foreign_state", tPmap.fall?.[cidStr]);
      setIf("autoconfig", autocfg.AutoConfig);
      setIf("default_write_policy", defaults["Write Policy"]);
      setIf("default_read_policy", defaults["Read Policy"]);
      setIf("default_strip_size", defaults["Strip Size"]);
      setIf("cache_when_bbu_bad", defaults["Cache When BBU Bad"]);
      setIf("enable_bios", bootBlk["Enable BIOS"]);
      setIf("stop_bios_on_error", bootBlk["Stop BIOS on Error"]);
      setIf("boot_pinned_cache", bootBlk["Allow Boot with Preserved Cache"]);
      setIf("auto_rebuild", policies["Auto Rebuild"]);
      for (const pr of arr(policies["Policies Table"])) {
        const pn = String(pr?.Policy || "").trim().toLowerCase();
        if (pn === "rebuild rate") setIf("rebuild_rate", pr.Current);
        else if (pn === "bgi rate") setIf("bgi_rate", pr.Current);
      }
      setIf("patrol_read", sched["Patrol Read Reoccurrence"]);
      setIf("consistency_check", sched["Consistency Check Reoccurrence"]);
      setIf("coercion_mode", policies["Drive Coercion Mode"] || defaults["Coercion Mode"]);
      setIf("direct_pd_mapping", defaults["Direct PD Mapping"]);
      setIf("uncertified_drives", defaults["Un-Certified Hard Disk Drives"]);
      setIf("secure_boot", secBoot["Secure Boot Enabled"]);
      if (cvList[0]) {
        setIf("cachevault", [cvList[0].Model, cvList[0].State ? `(${cvList[0].State})` : ""].filter(Boolean).join(" "));
      } else if (hwcfg.BBU) {
        setIf("cachevault", `BBU: ${hwcfg.BBU}`);
      }

      for (const [, list] of Object.entries(rd)) {
        if (!Array.isArray(list)) continue;
        for (const disk of list) {
          if (!disk || typeof disk !== "object" || disk["DG/VD"] == null) continue;
          const group = String(disk["DG/VD"]);
          const vdNum = group.includes("/") ? group.split("/")[1] : group;
          const vk = `${label} ${group}`;
          const oldV = vdMeta.get(vk) || {};
          const vprop = rd[`VD${vdNum} Properties`] || rd[`VD ${vdNum} Properties`] || {};
          const pol = decodeRaidCacheClient(
            disk.Cache || oldV.cache_code || "",
            vprop["Current Read Policy"] || vprop["Read Policy"] || "",
            vprop["Current Write Policy"] || vprop["Write Policy"] || "",
            vprop["IO Policy"] || vprop["Current Cache Policy"] || ""
          );
          let bootVd = String(vprop["Boot VD"] ?? oldV.boot_vd ?? "").trim();
          if (/^(yes|true|on|1)$/i.test(bootVd) && !entry.bootdrive) {
            entry.bootdrive = `VD:${vdNum}`;
          }
          vdMeta.set(vk, {
            ctrl: shortCtrl,
            vd_id: `${shortCtrl}/v${vdNum}`,
            dg_vd: group,
            cache_code: pol.code,
            read_policy: pol.read_policy,
            write_policy: pol.write_policy,
            io_policy: pol.io_policy,
            policy_summary: pol.summary,
            summary: pol.summary,
            disk_cache: String(vprop["Disk Cache Policy"] || oldV.disk_cache || "—").trim(),
            access: String(disk.Access || vprop["Current Access Policy"] || oldV.access || "—").trim(),
            strip_size: String(vprop["Strip Size"] || oldV.strip_size || "—").trim(),
            boot_vd: bootVd || "—",
          });
        }
      }
    }
  }
  for (const [vk, vm] of vdMeta.entries()) {
    const label = vk.split(" ").slice(0, 2).join(" ");
    const ce = ctrlCfg.get(label);
    if (ce?.bootdrive && (!vm.boot_vd || vm.boot_vd === "—")) {
      const bd = ce.bootdrive.toUpperCase().replace(/\s+/g, "");
      const vdNum = vm.vd_id.split("/v").pop();
      if (bd === `VD:${vdNum}` || bd === `VD${vdNum}`) vm.boot_vd = "Yes";
    }
  }
  return { ctrlCfg, vdMeta };
}

function buildOobInterfaces(i) {
  if (Array.isArray(i.oob_interfaces) && i.oob_interfaces.length) return i.oob_interfaces;
  const kv = fields(commandText(i.lan));
  if (kv["IP Address"] || kv["MAC Address"]) {
    const mac = (kv["MAC Address"] || "—").toUpperCase();
    const ip = kv["IP Address"] || "—";
    const hasIp = ip !== "—" && ip !== "0.0.0.0";
    return [
      {
        id: mac.replace(/[^0-9A-F]/g, "") || "LAN1",
        name: "Manager Ethernet Interface",
        mac,
        ipv4: hasIp ? ip : "—",
        netmask: hasIp ? kv["Subnet Mask"] || "—" : "—",
        gateway: hasIp ? kv["Default Gateway IP"] || "—" : "—",
        source: kv["IP Address Source"] || "—",
        vlan: kv["802.1q VLAN ID"] || "Disabled",
        link_status: hasIp ? "LinkUp" : "NoLink",
      },
    ];
  }
  return [];
}

function renderInspectionReportHtml(d, i, opts = {}) {
  const profile = detectDeviceProfile(i);
  const standalone = Boolean(opts.standalone);
  const forPrint = Boolean(opts.forPrint);
  const baseline = opts.baseline || null;
  const baseVals = baseline?.values || {};
  const baseComps = asObj(baseline?.components);
  const baseSysFw = asObj(baseComps.system_fw);
  const baseRaidFw = asObj(baseComps.raid_fw);
  const baseRaidCfg = asObj(baseComps.raid_cfg);
  const baseRaidVd = asObj(baseComps.raid_vd);
  const baseDiskFw = asObj(baseComps.disk_fw);
  const baseNicFw = asObj(baseComps.nic_fw);
  const baselines = opts.baselines || [];

  if (!profile) {
    return (
      `<div class="insp-report">` +
      `<div class="insp-banner"><div><h2>服务器硬件巡检 · 序列号: ${esc(clean(d.serial))}</h2>` +
      `<div class="insp-banner-sub">` +
      `<span>DMI 厂商/型号: <b>${esc(clean(i.vendor))} ${esc(clean(i.model))}</b></span>` +
      (!standalone ? `<span class="insp-mu insp-pxe-ip">PXE 临时 IP: <code>${esc(clean(d.ip))}</code></span>` : "") +
      `</div></div></div>` +
      `<div class="insp-body">` +
      `<div class="insp-warn"><b>当前机型暂未启用专项硬件抓取</b><br>` +
      `${esc(i.inspection_notice || "后端目前仅针对 中科可控 R6240H0、曙光 H620-G30 开放深度硬件与 SCELNX BIOS 参数抓取。后续将按独立机型配置扩展。")}</div>` +
      `<section class="insp-sec"><h3>基础登记信息</h3><div class="insp-grid">` +
      inspCard("整机 SN", esc(clean(d.serial))) +
      inspCard("DMI 厂商", esc(clean(i.vendor))) +
      inspCard("DMI 型号", esc(clean(i.model))) +
      inspCard("架构", esc(clean(i.arch))) +
      inspCard("Live 镜像", esc(clean(i.image))) +
      inspCard("BIOS 版本", esc(clean(i.bios_version))) +
      inspCard("最近签到", esc(d.seen ? date(d.seen) : "—")) +
      inspCard("PXE 临时带内 IP", `<code>${esc(clean(d.ip))}</code>`, "insp-pxe-ip") +
      `</div></section></div></div>`
    );
  }

  const sockets = buildCpuSockets(i);
  const mem = memoryModules(i.memory);
  const totalGiB = parseDimmTotalGiB(mem);
  const oob = buildOobInterfaces(i);
  const bmcSum = i.bmc_summary || {};
  const bmcKv = fields(commandText(i.bmc));
  const bmcIp = bmcSum.bmc_ip && bmcSum.bmc_ip !== "—" ? bmcSum.bmc_ip : oob.find((x) => !x.is_internal && x.ipv4 !== "—")?.ipv4 || "—";
  const bmcVer = bmcSum.bmc_version && bmcSum.bmc_version !== "—" ? bmcSum.bmc_version : bmcKv["Firmware Revision"] || "—";
  const cpldVer = bmcSum.cpld_version || "—";
  const raid = raidInfo(i);
  const raidExt = parseRaidDetailsClient(i);
  const disks = arr(i.disks?.blockdevices).filter((x) => x.type === "disk");
  const nvmeCtrl = arr(i.nvme_ctrl);
  const adapters = buildNicAdapters(i);
  const biosData = buildNormalizedBiosItems(i);
  const bmcUsers = arr(i.bmc_users);
  const healthOk = !(i.issues && i.issues.length);

  // Track non-BIOS hardware/firmware/RAID baseline deviations
  let hwDiffCount = 0;
  const checkBase = (secObj, key, actualVal) => {
    if (!baseline || !secObj || !Object.prototype.hasOwnProperty.call(secObj, key)) return null;
    const exp = String(secObj[key] ?? "").trim();
    const act = clean(actualVal);
    if (!exp || exp === "—") return null;
    if (act !== exp) {
      hwDiffCount++;
      return exp;
    }
    return "";
  };

  const baseDiffBdg = (exp) => (exp ? ` <span class="bdg bdg-yl" title="偏离黄金基线">基线: ${esc(exp)}</span>` : "");

  const inspBaseCard = (label, rawVal, valueHtml, secObj, baseKey) => {
    const exp = checkBase(secObj, baseKey, rawVal);
    return inspCard(label, valueHtml + baseDiffBdg(exp), exp ? "diff-card" : "");
  };

  // Annotate BIOS items against selected golden baseline
  let diffCount = 0;
  let nonDefaultCount = 0;
  const annotatedBios = biosData.items.map((it) => {
    const hasBase = Boolean(baseline && Object.prototype.hasOwnProperty.call(baseVals, it.key));
    const baseVal = hasBase ? baseVals[it.key] : "";
    const isDiff = hasBase && String(baseVal) !== String(it.raw_value ?? it.value);
    if (isDiff) diffCount++;
    if (it.non_default) nonDefaultCount++;
    return { ...it, hasBase, baseVal, isDiff };
  });

  const keyBiosItems = annotatedBios.filter((x) => x.is_key);
  const categories = ["全部", "★ 关键参数", ...new Set(annotatedBios.map((x) => x.category))];

  // 1. Overview Section (PXE temporary LAN IP moved to last card and hidden on print)
  const bmcUsersText = bmcUsers.length
    ? bmcUsers.map((u) => `${esc(clean(u.username))} <span class="insp-mu">(${esc(clean(u.role))})</span>`).join("、")
    : "—";
  const bootModeVal = i.boot_mode || i.local_bios?.mode;
  const fallbackBaseSysFw =
    baseline && baseline.bios_version && !baseSysFw["BIOS 固件版本"]
      ? { ...baseSysFw, "BIOS 固件版本": baseline.bios_version }
      : baseSysFw;

  const overviewSec =
    `<section class="insp-sec" id="sec-overview"><h3><span>系统概览</span>` +
    `<span class="insp-mu">${esc(i.scan_received ? "采集时间: " + date(i.scan_received) : "尚未完成完整扫描")}${i.scan_seconds ? ` · 耗时 ${i.scan_seconds}s` : ""}</span></h3>` +
    `<div class="insp-grid">` +
    inspCard("适配机型配置", `<span class="bdg bdg-bl">${esc(profile.name)}</span>`) +
    inspCard("SerialNumber", `<code>${esc(clean(d.serial))}</code>`) +
    inspCard("BMC IP", `<code>${esc(bmcIp)}</code>`) +
    inspCard("已配置带外用户", bmcUsersText) +
    inspCard("Manufacturer", esc(clean(i.vendor))) +
    inspCard("Model", esc(clean(i.model))) +
    inspCard("UUID", `<code>${esc(clean(i.uuid))}</code>`) +
    inspCard("HostName", esc(clean(i.hostname))) +
    inspBaseCard("BIOS Version", i.bios_version, `<code>${esc(clean(i.bios_version))}</code>`, fallbackBaseSysFw, "BIOS 固件版本") +
    inspBaseCard("BMC Version", bmcVer, `<code>${esc(clean(bmcVer))}</code>`, fallbackBaseSysFw, "BMC 固件版本") +
    inspBaseCard("CPLD Version", cpldVer, `<code>${esc(clean(cpldVer))}</code>`, fallbackBaseSysFw, "CPLD 固件版本") +
    inspBaseCard("CPU 微码", i.microcode, `<code>${esc(clean(i.microcode))}</code>`, fallbackBaseSysFw, "CPU 微码版本") +
    inspBaseCard("Boot Mode", bootModeVal, esc(clean(bootModeVal)), fallbackBaseSysFw, "系统引导模式") +
    inspCard("Processor Count", esc(String(sockets.length || "—"))) +
    inspCard("Total Memory (GiB)", esc(totalGiB ? `${totalGiB} (${mem.length} DIMM)` : mem.length ? `${mem.length} DIMM` : "—")) +
    inspCard("Status.Health", statusBdg(healthOk ? "OK" : "部分缺失")) +
    (!standalone ? inspCard("PXE 临时带内 IP", `<code>${esc(clean(d.ip))}</code>`, "insp-pxe-ip") : "") +
    `</div></section>`;

  // 2. CPU Section
  const runtimeEntries = Object.entries(i.local_bios?.runtime || {});
  const cpuSec =
    `<section class="insp-sec" id="sec-cpu"><h3><span>处理器详细信息 (Processors)</span>` +
    `<span class="insp-mu">共 ${sockets.length} 路处理器</span></h3>` +
    (sockets.length
      ? sockets
          .map(
            (s) =>
              `<h4>${esc(s.id)} <span class="insp-mu">${esc(s.socket)} | </span>${statusBdg(s.health || "OK")}</h4>` +
              `<div class="insp-grid sm">` +
              inspCard("Model", esc(clean(s.model))) +
              inspCard("Manufacturer", esc(clean(s.manufacturer))) +
              inspCard("Architecture", esc(clean(s.architecture))) +
              inspCard("InstructionSet", esc(clean(s.instruction_set))) +
              inspCard("TotalCores", esc(clean(s.total_cores))) +
              inspCard("TotalThreads", esc(clean(s.total_threads))) +
              inspCard("CurrentCores", esc(clean(s.current_cores))) +
              inspCard("Frequency (MHz)", esc(clean(s.frequency_mhz))) +
              inspCard("MaxSpeed (MHz)", esc(clean(s.max_speed_mhz))) +
              inspCard("SystemClock (MHz)", esc(clean(s.system_clock_mhz))) +
              inspCard("L1 Cache (KiB)", esc(clean(s.l1_cache_kib))) +
              inspCard("L2 Cache (KiB)", esc(clean(s.l2_cache_kib))) +
              inspCard("L3 Cache (KiB)", esc(clean(s.l3_cache_kib))) +
              inspCard("Family/Model/Step", `<code>${esc(clean(s.family_model_step))}</code>`) +
              inspCard("IdentRegisters", `<code>${esc(clean(s.ident_registers))}</code>`) +
              inspCard("State", statusBdg(s.state || "Enabled")) +
              `</div>`
          )
          .join("")
      : `<p class="insp-mu">暂未采集到处理器插槽信息。</p>`) +
    (runtimeEntries.length
      ? `<h5>Linux 内核实际运行态参数</h5><div class="insp-grid sm">` +
        runtimeEntries.map(([k, v]) => inspCard(k, statusBdg(v))).join("") +
        `</div>`
      : "") +
    `</section>`;

  // 3. Memory Section (with real in-band EDAC + IPMI SEL ECC health)
  const memEcc = asObj(i.memory_ecc);
  const edac = asObj(memEcc.edac);
  const selMem = asObj(memEcc.sel);
  const eccHasData = Boolean(memEcc.status && memEcc.status !== "unknown");
  const edacDimms = arr(edac.dimms);
  const selMemEvents = arr(selMem.events);
  const normLoc = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

  function dimmHealthCell(locator) {
    if (!eccHasData) return statusBdg("—");
    const nl = normLoc(locator);
    let ce = 0;
    let ue = 0;
    let matched = false;
    if (nl) {
      for (const ed of edacDimms) {
        const el = normLoc(ed.label);
        if (el && (el.includes(nl) || nl.includes(el))) {
          ce += Number(ed.ce) || 0;
          ue += Number(ed.ue) || 0;
          matched = true;
        }
      }
      for (const ev of selMemEvents) {
        const sl = normLoc(ev.locator || ev.sensor);
        if (sl && (sl.includes(nl) || nl.includes(sl))) {
          if (ev.level === "ue") ue++;
          else if (ev.level === "ce") ce++;
          matched = true;
        }
      }
    }
    if (ue > 0) return `<span class="bdg bdg-rd">异常 (UE:${ue})</span>`;
    if (ce > 0) return `<span class="bdg bdg-yl">告警 (CE:${ce})</span>`;
    if (memEcc.status === "ok" || matched) return statusBdg("OK");
    return `<span class="bdg bdg-yl">见上方汇总</span>`;
  }

  const eccBanner = eccHasData
    ? `<div class="${memEcc.status === "error" ? "insp-alert" : memEcc.status === "warn" ? "insp-warn" : "insp-sub"}">` +
      `<b>带内内存 ECC 健康汇总（EDAC + IPMI SEL，免密）：</b>` +
      `状态 ${statusBdg(memEcc.status === "error" ? "异常" : memEcc.status === "warn" ? "告警" : "OK")} · ` +
      `可纠正错误 (CE): <b>${Number(memEcc.total_ce) || 0}</b> · ` +
      `不可纠正错误 (UE): <b>${Number(memEcc.total_ue) || 0}</b> · ` +
      `EDAC 控制器: ${edac.available ? `${arr(edac.controllers).length} 个` : "未启用"} · ` +
      `IPMI SEL 内存事件: ${selMem.available ? `${Number(selMem.total_events) || 0} 条` : "未采集"}` +
      `</div>`
    : `<div class="insp-sub">当前记录尚未包含带内 ECC（EDAC / IPMI SEL）数据，点击右上角「重新扫描」即可自动采集内存 CE/UE 健康状态。</div>`;

  const selEventsHtml = selMemEvents.length
    ? `<details${forPrint ? " open" : ""} style="margin-top:8px"><summary><b>IPMI SEL 内存相关告警日志 (${selMemEvents.length} 条)</b></summary>` +
      inspTable(
        ["记录 ID", "时间", "传感器", "槽位", "事件描述", "级别"],
        selMemEvents.map((ev) => [
          `<code>${esc(clean(ev.id))}</code>`,
          esc(clean(ev.time)),
          esc(clean(ev.sensor)),
          `<code>${esc(clean(ev.locator))}</code>`,
          { html: esc(clean(ev.event)), wrap: true },
          ev.level === "ue"
            ? `<span class="bdg bdg-rd">UE 不可纠正</span>`
            : ev.level === "ce"
              ? `<span class="bdg bdg-yl">CE 可纠正</span>`
              : `<span class="bdg bdg-gy">信息</span>`,
        ])
      ) +
      `</details>`
    : "";

  const memSec =
    `<section class="insp-sec" id="sec-mem"><h3><span>内存条明细 (Memory Modules) — 共 ${mem.length} 条${totalGiB ? ` (${totalGiB} GiB)` : ""}</span></h3>` +
    eccBanner +
    inspTable(
      ["槽位 (Locator)", "容量", "类型", "运行频率", "额定频率", "厂商", "序列号", "PartNumber", "Rank", "数据/总位宽", "健康 (ECC)"],
      mem.map((m) => [
        `<code>${esc(clean(m.Locator))}</code>`,
        esc(clean(m.Size)),
        esc(clean(m.Type)),
        esc(clean(m["Configured Memory Speed"] || m.Speed)),
        esc(clean(m.Speed)),
        esc(clean(m.Manufacturer)),
        `<b>${esc(clean(m["Serial Number"]))}</b>`,
        `<code>${esc(clean(m["Part Number"]))}</code>`,
        esc(clean(m.Rank)),
        esc(`${clean(m["Data Width"])} / ${clean(m["Total Width"])}`),
        dimmHealthCell(m.Locator),
      ])
    ) +
    selEventsHtml +
    `</section>`;

  // 4. Storage & RAID Section (with RAID Controller Config: BootDrive, FDO, JBOD, VD Policies & Disk FW baseline diff)
  const seenDiskModelChecked = new Set();
  const checkDiskModelFw = (rawModel, rawFw) => {
    const mKey = String(rawModel || "").replace(/\s+/g, " ").trim();
    const fwVal = String(rawFw || "").trim();
    if (!baseline || !mKey || !fwVal || fwVal === "—" || !Object.prototype.hasOwnProperty.call(baseDiskFw, mKey)) return "";
    const exp = String(baseDiskFw[mKey] || "").trim();
    if (!exp || exp === "—" || exp === fwVal) return "";
    if (!seenDiskModelChecked.has(mKey)) {
      seenDiskModelChecked.add(mKey);
      hwDiffCount++;
    }
    return exp;
  };

  const ctrlIds = [...new Set([...raid.ctrl.map((c) => c[0]), ...raid.vd.map((v) => v[0]), ...raid.pd.map((p) => p[0])])];
  const raidBlocksHtml = ctrlIds
    .map((cid) => {
      const cRows = raid.ctrl.filter((c) => c[0] === cid);
      const vRows = raid.vd.filter((v) => v[0] === cid);
      const pRows = raid.pd.filter((p) => p[0] === cid);
      const ctrlModel = cRows[0]?.[1] || "RAID 控制器";
      const cfg = raidExt.ctrlCfg.get(cid) || {};
      const pfx = cfg.ctrl || cid.split(" ")[1] || "/c0";

      const cfgCards = [
        ["启动盘 (BootDrive)", cfg.bootdrive, `<code>${esc(clean(cfg.bootdrive))}</code>`, `${pfx} · 启动盘 (BootDrive)`],
        ["固件设备顺序 (FDO)", cfg.fdo, statusBdg(cfg.fdo || "—"), `${pfx} · 固件设备顺序 (FDO)`],
        ["工作模式 (Personality)", cfg.personality || cRows[0]?.[8], esc(clean(cfg.personality || cRows[0]?.[8])), `${pfx} · 工作模式 (Personality)`],
        ["JBOD 模式", cfg.jbod, statusBdg(cfg.jbod || "—"), `${pfx} · JBOD 模式`],
        ["外部配置自动导入", cfg.foreign_auto_import, statusBdg(cfg.foreign_auto_import || "—"), `${pfx} · 外部配置自动导入 (ForeignAutoImport)`],
        ["外部配置状态 (Foreign)", cfg.foreign_state, esc(clean(cfg.foreign_state)), `${pfx} · 外部配置状态 (Foreign)`],
        ["AutoConfig 策略", cfg.autoconfig, `<code>${esc(clean(cfg.autoconfig))}</code>`, `${pfx} · AutoConfig 策略`],
        ["默认写策略 (Default Write)", cfg.default_write_policy, `<code>${esc(clean(cfg.default_write_policy))}</code>`, `${pfx} · 默认写策略 (Default Write)`],
        ["默认读策略 (Default Read)", cfg.default_read_policy, `<code>${esc(clean(cfg.default_read_policy))}</code>`, `${pfx} · 默认读策略 (Default Read)`],
        ["默认条带 (Default Strip)", cfg.default_strip_size, `<code>${esc(clean(cfg.default_strip_size))}</code>`, `${pfx} · 默认条带 (Default Strip)`],
        ["BBU 故障写缓存", cfg.cache_when_bbu_bad, esc(clean(cfg.cache_when_bbu_bad)), `${pfx} · BBU 故障写缓存`],
        ["RAID OPROM / BIOS", cfg.enable_bios, statusBdg(cfg.enable_bios || "—"), `${pfx} · RAID OPROM/BIOS`],
        ["错误暂停启动 (SOE)", cfg.stop_bios_on_error, esc(clean(cfg.stop_bios_on_error)), `${pfx} · 错误暂停启动 (Stop on Error)`],
        ["自动重构 (Auto Rebuild)", cfg.auto_rebuild, statusBdg(cfg.auto_rebuild || "—"), `${pfx} · 自动重构 (Auto Rebuild)`],
        ["Rebuild / BGI 速率", cfg.rebuild_rate ? `${cfg.rebuild_rate} / ${clean(cfg.bgi_rate)}` : "", esc(cfg.rebuild_rate ? `${cfg.rebuild_rate} / ${clean(cfg.bgi_rate)}` : "—"), `${pfx} · Rebuild 速率`],
        ["巡检读周期 (PatrolRead)", cfg.patrol_read, esc(clean(cfg.patrol_read)), `${pfx} · 巡检读周期 (Patrol Read)`],
        ["一致性校验周期 (CC)", cfg.consistency_check, esc(clean(cfg.consistency_check)), `${pfx} · 一致性校验周期 (CC)`],
        ["Direct PD Mapping", cfg.direct_pd_mapping, esc(clean(cfg.direct_pd_mapping)), `${pfx} · Direct PD Mapping`],
        ["控制器 Secure Boot", cfg.secure_boot, statusBdg(cfg.secure_boot || "—"), `${pfx} · 控制器 Secure Boot`],
        ["CacheVault / BBU", cfg.cachevault, esc(clean(cfg.cachevault)), ""],
      ].filter(([, rawV, , bKey]) => clean(rawV) !== "—" || bKey.includes("BootDrive") || bKey.includes("FDO") || (baseline && baseRaidCfg[bKey]));

      return (
        `<h4>控制器: ${esc(cid)} <span class="insp-mu">(${esc(clean(ctrlModel))})</span></h4>` +
        (cRows.length
          ? `<h5>1. RAID 控制器与固件信息</h5>` +
            inspTable(
              ["控制器", "型号", "SerialNumber", "PCI 地址", "FirmwarePackage", "固件版本", "RAID BIOS / NVDATA", "驱动", "驱动版本", "模式", "健康"],
              cRows.map((c) => {
                const expPkg = checkBase(baseRaidFw, `${pfx} · Firmware Package`, c[4]);
                const expFw = checkBase(baseRaidFw, `${pfx} · Firmware Version`, c[5]);
                const expBios = checkBase(baseRaidFw, `${pfx} · RAID BIOS 版本`, cfg.bios_version);
                const expNv = checkBase(baseRaidFw, `${pfx} · NVDATA 版本`, cfg.nvdata_version);
                const hasRowDiff = Boolean(expPkg || expFw || expBios || expNv);
                return {
                  _cls: hasRowDiff ? "diff-row" : "",
                  cells: [
                    `<code>${esc(clean(c[0]))}</code>`,
                    esc(clean(c[1])),
                    `<b>${esc(clean(c[2]))}</b>`,
                    `<code>${esc(clean(c[3]))}</code>`,
                    `<code>${esc(clean(c[4]))}</code>${baseDiffBdg(expPkg)}`,
                    `<code>${esc(clean(c[5]))}</code>${baseDiffBdg(expFw)}`,
                    `<code>${esc(clean(cfg.bios_version))}</code> / <code>${esc(clean(cfg.nvdata_version))}</code>${baseDiffBdg(expBios || expNv)}`,
                    esc(clean(c[6])),
                    esc(clean(c[7])),
                    esc(clean(c[8])),
                    statusBdg("OK"),
                  ],
                };
              })
            )
          : "") +
        (cfgCards.length
          ? `<h5>2. RAID 控制器配置属性（BootDrive / FDO / 策略）</h5>` +
            `<div class="insp-grid sm" style="margin-bottom:10px">` +
            cfgCards
              .map(([label, rawV, vHtml, bKey]) =>
                bKey ? inspBaseCard(label, rawV, vHtml, baseRaidCfg, bKey) : inspCard(label, vHtml)
              )
              .join("") +
            `</div>`
          : "") +
        (vRows.length
          ? `<h5>3. RAID 组 / 逻辑卷与读写策略 (Volumes)</h5>` +
            inspTable(
              ["DG/VD", "RAID 级别", "容量", "状态", "读写缓存策略 (Read / Write / IO)", "磁盘缓存", "条带", "启动卷 (BootVD)", "OS 盘符", "关联物理盘", "健康"],
              vRows.map((v) => {
                const dg = String(v[1] || "").split("/")[0];
                const vm = raidExt.vdMeta.get(`${cid} ${v[1]}`) || decodeRaidCacheClient(v[5]);
                const vpfx = `${vm.vd_id || `${pfx}/v${String(v[1] || "").split("/")[1] || "0"}`} (${v[1]})`;
                const expLvl = checkBase(baseRaidVd, `${vpfx} · RAID 级别`, v[2]);
                const expCache = checkBase(baseRaidVd, `${vpfx} · 缓存策略码 (Cache)`, v[5]);
                const expRp = !expCache ? checkBase(baseRaidVd, `${vpfx} · 读策略 (Read Policy)`, vm.read_policy) : "";
                const expWp = !expCache ? checkBase(baseRaidVd, `${vpfx} · 写策略 (Write Policy)`, vm.write_policy) : "";
                const expDc = checkBase(baseRaidVd, `${vpfx} · 磁盘缓存 (Disk Cache)`, vm.disk_cache);
                const expStrip = checkBase(baseRaidVd, `${vpfx} · 条带大小 (Strip Size)`, v[11]);
                const expBoot = checkBase(baseRaidVd, `${vpfx} · 启动卷 (BootDrive/BootVD)`, vm.boot_vd ?? v[12]);
                const memberDrives = pRows
                  .filter((p) => /^\d+$/.test(dg) && String(p[3]) === dg)
                  .map((p) => `<code>${esc(clean(p[1]))}</code> (${esc(clean(p[4]))}, ${esc(clean(p[8]))})`)
                  .join("<br>");
                const rowDiff = Boolean(expLvl || expCache || expRp || expWp || expDc || expStrip || expBoot);
                return {
                  _cls: rowDiff ? "diff-row" : "",
                  cells: [
                    `<code>${esc(clean(v[1]))}</code>`,
                    `<b>${esc(clean(v[2]))}</b>${baseDiffBdg(expLvl)}`,
                    esc(clean(v[3])),
                    statusBdg(v[4]),
                    { html: `<code>${esc(clean(v[5]))}</code> <span class="insp-mu">${esc(vm.summary && vm.summary !== v[5] ? vm.summary.replace(/^\S+\s*/, "") : "")}</span>${baseDiffBdg(expCache || expWp || expRp)}`, wrap: true },
                    `${esc(clean(vm.disk_cache))}${baseDiffBdg(expDc)}`,
                    `${esc(clean(v[11]))}${baseDiffBdg(expStrip)}`,
                    `${statusBdg(clean(vm.boot_vd ?? v[12]))}${baseDiffBdg(expBoot)}`,
                    `<code>${esc(clean(v[7]))}</code>`,
                    { html: memberDrives || "—", wrap: true },
                    statusBdg(/optl|optimal|ok/i.test(String(v[4])) ? "OK" : v[4] || "—"),
                  ],
                };
              })
            )
          : "") +
        (pRows.length
          ? `<h5>4. 物理硬盘明细与固件 (Physical Drives)</h5>` +
            inspTable(
              ["槽位", "DID", "DG", "型号", "序列号", "固件", "协议", "介质", "容量", "速率", "温度", "介质/预测错误", "WWN / SAS", "健康"],
              pRows.map((p) => {
                const errs = `${clean(p[15])} / ${clean(p[17])}`;
                const healthy = /onln|online|ugood|JBOD|ok/i.test(String(p[11] || "")) && (!Number(p[15]) && !Number(p[17]));
                const expDiskFw = checkDiskModelFw(p[4], p[7]);
                return {
                  _cls: expDiskFw ? "diff-row" : "",
                  cells: [
                    `<code>${esc(clean(p[1]))}</code>`,
                    esc(clean(p[2])),
                    esc(clean(p[3])),
                    esc(clean(p[4])),
                    `<b>${esc(clean(p[5]))}</b>`,
                    `<code>${esc(clean(p[7]))}</code>${baseDiffBdg(expDiskFw)}`,
                    esc(clean(p[9])),
                    esc(clean(p[10])),
                    esc(clean(p[8])),
                    esc(clean(p[13])),
                    esc(clean(p[14])),
                    esc(errs),
                    `<code>${esc(clean(p[6]))}</code>`,
                    statusBdg(healthy ? "OK" : p[11] || "—"),
                  ],
                };
              })
            )
          : "")
      );
    })
    .join('<hr style="border:0;border-top:1px dashed var(--insp-bd);margin:12px 0">');

  const osDisksHtml =
    `<h4>OS 可见块设备与 NVMe SMART 明细 <span class="insp-mu">(共 ${disks.length} 块磁盘${nvmeCtrl.length ? ` · ${nvmeCtrl.length} 个 NVMe 控制器` : ""})</span></h4>` +
    inspTable(
      ["设备路径", "型号", "序列号", "固件", "容量", "协议", "温度", "通电(h)", "剩余寿命/备用%", "WWN", "SMART 健康"],
      disks.map((x) => {
        const path = x.path || "/dev/" + x.name;
        const sm = i.smart?.[path] || {};
        const nh = sm.nvme_smart_health_information_log || {};
        const life =
          nh.percentage_used != null
            ? `${Math.max(0, 100 - Number(nh.percentage_used))}% (备用 ${nh.available_spare ?? "—"}%)`
            : "—";
        const passed = typeof sm.smart_status?.passed === "boolean" ? (sm.smart_status.passed ? "OK" : "异常") : "—";
        const fwVal = sm.firmware_version || x.rev;
        const modelVal = x.model || sm.model_name;
        const expDiskFw = checkDiskModelFw(modelVal, fwVal);
        return {
          _cls: expDiskFw ? "diff-row" : "",
          cells: [
            `<code>${esc(path)}</code>`,
            esc(clean(modelVal)),
            `<b>${esc(clean(x.serial || sm.serial_number))}</b>`,
            `<code>${esc(clean(fwVal))}</code>${baseDiffBdg(expDiskFw)}`,
            esc(sizeText(x.size)),
            esc(clean(x.tran)).toUpperCase(),
            esc(sm.temperature?.current != null ? sm.temperature.current + "°C" : "—"),
            esc(sm.power_on_time?.hours != null ? String(sm.power_on_time.hours) : "—"),
            esc(life),
            `<code>${esc(clean(x.wwn))}</code>`,
            statusBdg(passed),
          ],
        };
      })
    );

  const storageSec =
    `<section class="insp-sec" id="sec-storage"><h3><span>存储系统、RAID 配置与物理硬盘 (Storage & RAID)</span></h3>` +
    (raidBlocksHtml || `<p class="insp-mu">未检测到硬件 RAID 控制器输出，仅展示 OS 直通磁盘。</p>`) +
    osDisksHtml +
    `</section>`;

  // 5. NIC & Optical Transceivers Section (including unbound PCIe NICs & firmware baseline check)
  const unboundAdapters = adapters.filter((a) => a.unbound);
  const totalPorts = adapters.reduce((acc, a) => acc + a.ports.length, 0);
  const seenNicModelChecked = new Set();
  const checkNicModelFw = (bKey, rawFw) => {
    const k = String(bKey || "").replace(/\s+/g, " ").trim();
    const fw = String(rawFw || "").trim();
    if (!baseline || !k || !fw || fw === "—" || !Object.prototype.hasOwnProperty.call(baseNicFw, k)) return "";
    const exp = String(baseNicFw[k] || "").trim();
    if (!exp || exp === "—" || exp === fw) return "";
    if (!seenNicModelChecked.has(k)) {
      seenNicModelChecked.add(k);
      hwDiffCount++;
    }
    return exp;
  };

  const nicSec =
    `<section class="insp-sec" id="sec-nic"><h3><span>网卡设备、固件与光模块 (Network Adapters & Firmware)</span>` +
    `<span class="insp-mu">共 ${adapters.length} 张物理网卡 / ${totalPorts} 个端口（已驱动 ${arr(i.network).length} 口${
      unboundAdapters.length ? ` · 未绑定驱动 ${unboundAdapters.length} 张` : ""
    }）</span></h3>` +
    (unboundAdapters.length
      ? `<div class="insp-warn">检测到 <b>${unboundAdapters.length}</b> 张 PCIe 物理网卡未绑定当前 PXE 内核驱动（未生成 Linux 网口），已通过 PCIe 总线与厂商工具（如 <code>wxtool</code>）补齐固件版本、VPD 序列号与物理 MAC。</div>`
      : "") +
    inspTable(
      ["物理网卡 / 槽位", "厂商", "型号描述", "固件版本", "驱动绑定", "PSID / VPD SN", "PCIe 链路", "Root/Port BDF", "状态"],
      adapters.map((a) => {
        const anyUp = a.ports.some((p) => /^up$/i.test(p.state));
        const expNicFw = checkNicModelFw(a.baselineKey, a.firmware);
        return {
          _cls: expNicFw ? "diff-row" : "",
          cells: [
            `<b>${esc(a.name)}</b>`,
            esc(clean(a.vendor)),
            { html: esc(clean(a.model)), wrap: true },
            `<code>${esc(clean(a.firmware))}</code>${baseDiffBdg(expNicFw)}`,
            a.unbound ? statusBdg("未绑定") : esc(clean(a.driver)),
            `<code>${esc(clean(a.psid))}</code>`,
            esc(clean(a.link_cap)),
            `<code>${esc(clean(a.bdf))}</code>`,
            statusBdg(a.unbound ? "未绑定" : anyUp ? "LinkUp" : "OK"),
          ],
        };
      })
    ) +
    (adapters.length
      ? `<h5>网口 MAC、带内 IP 与光模块 / 厂商工具明细</h5>` +
        adapters
          .map(
            (a) =>
              `<h5>${esc(a.name)} <span class="insp-mu">${esc(clean(a.vendor))} | FW: ${esc(clean(a.firmware))} | Driver: ${esc(clean(a.driver))}</span></h5>` +
              inspTable(
                ["接口名", "MAC 地址", "永久 MAC", "链路状态", "协商速率", "带内 IPv4/IPv6", "BDF", "光模块 / 厂商工具信息"],
                a.ports.map((p) => [
                  `<code>${esc(p.ifname)}</code>`,
                  `<code>${esc(p.mac)}</code>`,
                  `<code>${esc(clean(p.perm_mac))}</code>`,
                  statusBdg(p.state),
                  esc(p.speed),
                  esc(p.ips),
                  `<code>${esc(p.bdf)}</code>`,
                  { html: esc(p.module), wrap: true },
                ])
              )
          )
          .join("")
      : "") +
    `</section>`;

  // 6. OOB BMC Ethernet Interfaces Section
  const oobSec =
    `<section class="insp-sec" id="sec-oob"><h3><span>带外管理口 (BMC Ethernet Interfaces · 带内 IPMI 免密抓取)</span></h3>` +
    inspTable(
      ["接口 ID", "接口名称 / 通道", "MAC 地址", "IPv4 地址", "子网掩码", "默认网关", "地址来源", "VLAN", "LinkStatus"],
      oob.map((o) => [
        `<code>${esc(clean(o.id))}</code>`,
        esc(clean(o.name)),
        `<code>${esc(clean(o.mac))}</code>`,
        `<b>${esc(clean(o.ipv4))}</b>`,
        esc(clean(o.netmask)),
        esc(clean(o.gateway)),
        esc(clean(o.source)),
        esc(clean(o.vlan)),
        statusBdg(o.link_status || "—"),
      ])
    ) +
    `</section>`;

  // 7. BIOS Settings (SCELNX_64 + Model Dictionary + Golden Baseline Diff)
  const renderBiosCard = (it, pinned = false) => {
    const tipParts = [];
    if (it.tip) tipParts.push(it.tip);
    if (it.help) tipParts.push(it.help);
    if (it.map_string) tipParts.push("MapString: " + it.map_string);
    if (it.token) tipParts.push("Token: " + it.token);
    if (it.options?.length) tipParts.push("可选项: " + it.options.join(" / "));
    const tip = tipParts.join(" | ");
    const cls = [
      "bios-item",
      pinned ? "key-card" : "",
      it.isDiff ? "diff-card" : "",
    ]
      .filter(Boolean)
      .join(" ");
    const searchBlob = `${it.key} ${it.zh_label || ""} ${it.map_string || ""} ${it.value} ${it.category}`.toLowerCase();
    return (
      `<div class="insp-card ${cls}" data-bcat="${esc(it.category)}" data-bkey="${it.is_key ? "1" : "0"}" ` +
      `data-bdiff="${it.isDiff ? "1" : "0"}" data-bnondef="${it.non_default ? "1" : "0"}" data-bsearch="${esc(searchBlob)}" ` +
      `title="${esc(tip || it.key)}">` +
      (it.zh_label ? `<div class="insp-zh">${esc(it.zh_label)}</div>` : "") +
      `<div class="insp-cl"><span>${esc(it.key)}</span>${it.map_string && it.map_string !== it.key ? `<code>${esc(it.map_string)}</code>` : ""}</div>` +
      `<div class="insp-cv">${statusBdg(it.value)}` +
      (it.isDiff ? `<span class="bdg bdg-yl" title="偏离黄金基线">基线: ${esc(it.baseVal)}</span>` : "") +
      (it.non_default && !it.isDiff ? `<span class="bdg bdg-gy" title="与 BIOS 出厂默认值不同">默认: ${esc(it.default)}</span>` : "") +
      `</div>` +
      `</div>`
    );
  };

  const baselineBanner = baseline
    ? diffCount === 0
      ? `<span class="bdg bdg-gn">✓ 与基线「${esc(baseline.name)}」完全一致</span>`
      : `<span class="bdg bdg-yl">⚠ 偏离基线「${esc(baseline.name)}」共 ${diffCount} 项</span>`
    : `<span class="bdg bdg-gy">未选择对比基线</span>`;

  const baselineControlsHtml = (selId, btnId) =>
    !standalone
      ? `<span style="margin-left:auto;display:flex;gap:6px;align-items:center;flex-wrap:wrap">` +
        `<label>对比基线: <select id="${selId}"><option value="">— 不对比基线 —</option>` +
        baselines
          .map(
            (b) =>
              `<option value="${b.id}" ${baseline && baseline.id === b.id ? "selected" : ""}>${esc(b.name)}${b.is_default ? " (默认)" : ""} [BIOS:${b.item_count} / 固件&RAID:${b.component_count ?? 0}]</option>`
          )
          .join("") +
        `</select></label>` +
        `<button id="${btnId}" class="primary">存为 ${esc(profile.name)} 黄金基线</button>` +
        `</span>`
      : "";

  const totalAllDiffs = hwDiffCount + diffCount;
  const globalBaselineBar =
    baseline || (!standalone && baselines.length)
      ? `<div class="${baseline && totalAllDiffs > 0 ? "insp-warn" : "insp-sub"}" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px">` +
        (baseline
          ? `<span><b>黄金基线核查「${esc(baseline.name)}」：</b>` +
            (totalAllDiffs === 0
              ? `<span class="bdg bdg-gn">✓ 全维度（固件 / RAID策略 / BIOS）均符合基线</span>`
              : `<span class="bdg bdg-yl">⚠ 共发现 ${totalAllDiffs} 项偏离</span> ` +
                `<span class="insp-mu">（整机/RAID/硬盘/网卡固件与配置偏离 <b>${hwDiffCount}</b> 项 · BIOS 参数偏离 <b>${diffCount}</b> 项）</span>`) +
            `</span>`
          : `<span>当前机型共有 <b>${baselines.length}</b> 个已保存的黄金基线，可选择基线核查固件、RAID 策略与 BIOS 参数。</span>`) +
        baselineControlsHtml("inspTopBaselineSel", "inspTopSaveBaseline") +
        `</div>`
      : "";

  const biosToolbar =
    `<div class="bios-bar">` +
    `<div class="bios-bar-row">` +
    `<span>来源: <b>${esc(biosData.source)}</b> · 共 <b>${annotatedBios.length}</b> 项（关键项 <b>${keyBiosItems.length}</b>，非出厂默认 <b>${nonDefaultCount}</b>）</span>` +
    baselineBanner +
    baselineControlsHtml("inspBaselineSel", "inspSaveBaseline") +
    `</div>` +
    `<div class="bios-bar-row">` +
    `<input type="search" id="inspBiosSearch" placeholder="搜索 BIOS 参数名 / 中文释义 / MapString / 值...">` +
    `<label><input type="checkbox" id="inspOnlyDiff" ${diffCount > 0 && opts.filterDiff ? "checked" : ""}> 仅看偏离基线 (${diffCount})</label>` +
    `<label><input type="checkbox" id="inspOnlyNonDef"> 仅看非出厂默认 (${nonDefaultCount})</label>` +
    `<span class="insp-mu" id="inspBiosCount"></span>` +
    `</div>` +
    `<div class="bios-cats" id="inspBiosCats">` +
    categories
      .map((c, idx) => `<button type="button" data-cat="${esc(c)}" class="${idx === 0 ? "active" : ""}">${esc(c)}</button>`)
      .join("") +
    `</div></div>`;

  const biosSec =
    `<section class="insp-sec" id="sec-bios"><h3><span>BIOS 设置属性 (SCELNX_64 · ${esc(profile.name)})</span>` +
    `<span class="insp-mu">${esc(biosData.status)}</span></h3>` +
    (annotatedBios.length
      ? biosToolbar +
        (keyBiosItems.length
          ? `<div id="inspKeyBiosWrap"><h4>★ ${esc(profile.name)} 核心关注 BIOS 参数 (${keyBiosItems.length} 项)</h4>` +
            `<div class="insp-grid bios-grid" style="margin-bottom:12px">${keyBiosItems.map((it) => renderBiosCard(it, true)).join("")}</div></div>`
          : "") +
        `<h4>全部 BIOS 导出属性明细</h4>` +
        `<div class="insp-grid bios-grid" id="inspBiosGrid">${annotatedBios.map((it) => renderBiosCard(it, false)).join("")}</div>`
      : `<div class="insp-sub">尚未采集到 SCELNX_64 BIOS 参数。请确认镜像已内置 <code>pxe-scelnx</code>，或在「文件库 → tools/BIOS」向该设备下发一次 SCELNX_64 采集。<br>` +
        (!standalone ? `<div style="margin-top:6px;display:flex;gap:8px;align-items:center;flex-wrap:wrap"><span class="insp-mu">状态：${esc(biosData.status || "无记录")}</span>${baselineControlsHtml("inspBaselineSel", "inspSaveBaseline")}</div>` : `<span class="insp-mu">状态：${esc(biosData.status || "无记录")}</span>`) +
        `</div>`) +
    (biosData.bootEntries.length
      ? `<h4>UEFI 启动项序列明细 (共 ${biosData.bootEntries.length} 项)</h4>` +
        inspTable(
          ["启动顺序", "Boot ID", "引导项名称", "启用状态"],
          biosData.bootEntries.map((b) => [
            esc(String(b.order)),
            `<code>${esc(clean(b.boot_id))}</code>`,
            { html: esc(clean(b.label)), wrap: true },
            statusBdg(b.enabled ? "Enabled" : "Disabled"),
          ])
        )
      : "") +
    `</section>`;

  // 8. BMC AccountService / IPMI Users Section
  const userCh = i.bmc_summary?.user_channel;
  const acctSec =
    `<section class="insp-sec" id="sec-acct"><h3><span>BMC 用户账户管理 (AccountService · 带内 IPMI)</span>` +
    `<span class="insp-mu">已记录 ${bmcUsers.length} 个已配置用户${userCh != null ? ` · 通道 ${userCh}` : ""}</span></h3>` +
    inspTable(
      ["用户 ID", "用户名", "权限角色 (Role)", "IPMI 消息访问", "链路认证", "启用状态"],
      bmcUsers.map((u) => [
        `<code>${esc(clean(u.id))}</code>`,
        `<b>${esc(clean(u.username))}</b>`,
        esc(clean(u.role)),
        statusBdg(u.ipmi_msg ? "Enabled" : "Disabled"),
        statusBdg(u.link_auth ? "Enabled" : "Disabled"),
        statusBdg(u.enabled ? "True" : "False"),
      ])
    ) +
    `</section>`;

  // 9. PCIe Binding, Sensors & Diagnostics (Collapsible)
  const pciDevs = arr(i.pci_devices);
  const pciLines = (commandText(i.pci) || "").split("\n");
  const sensorRows = (commandText(i.sensors) || "")
    .split("\n")
    .filter((l) => l.includes("|"))
    .map((l) => l.split("|").slice(0, 4).map((x) => x.trim()))
    .filter((r) => r[0] && r[1] && !/na|no reading/i.test(r[1]));

  const diagSec =
    `<section class="insp-sec" id="sec-diag"><h3><span>PCIe 驱动绑定、传感器与采集诊断</span></h3>` +
    `<details open><summary><b>PCIe 设备与内核驱动绑定 (${pciDevs.length} 项)</b></summary>` +
    inspTable(
      ["BDF", "物理槽位", "设备名称", "Vendor:Device", "NUMA", "当前速率/宽度", "最大速率/宽度", "绑定驱动", "内核模块"],
      pciDevs.map((p) => {
        const desc =
          pciLines
            .find((l) => l.startsWith(p.bdf + " ") || (String(p.bdf).startsWith("0000:") && l.startsWith(p.bdf.slice(5) + " ")))
            ?.split(": ")
            .slice(1)
            .join(": ") || "—";
        return [
          `<code>${esc(clean(p.bdf))}</code>`,
          esc(clean(p.slot)),
          { html: esc(desc), wrap: true },
          `<code>${esc(canon(p.vendor) + ":" + canon(p.device))}</code>`,
          esc(clean(p.numa_node)),
          esc(p.current_link_speed ? `${p.current_link_speed} x${p.current_link_width || "?"}` : "—"),
          esc(p.max_link_speed ? `${p.max_link_speed} x${p.max_link_width || "?"}` : "—"),
          p.driver ? `<code>${esc(p.driver)}</code>` : statusBdg("未绑定"),
          esc(clean(p.module)),
        ];
      })
    ) +
    `</details>` +
    (sensorRows.length
      ? `<details${forPrint ? " open" : ""}><summary><b>IPMI 传感器有效读数 (${sensorRows.length} 项)</b></summary>` +
        inspTable(
          ["传感器名称", "当前读数", "单位", "状态"],
          sensorRows.map((s) => [esc(s[0]), `<b>${esc(s[1])}</b>`, esc(s[2]), statusBdg(s[3] === "ok" ? "OK" : s[3])])
        ) +
        `</details>`
      : "") +
    (!standalone
      ? `<details class="no-print"><summary><b>原始采集 JSON 记录</b></summary><pre style="max-height:42vh;overflow:auto;font-size:11.5px">${esc(
          JSON.stringify(i, null, 2)
        )}</pre></details>`
      : "") +
    `</section>`;

  const navItems = [
    ["overview", "系统概览", "overview"],
    ["cpu", "处理器", "cpu"],
    ["mem", "内存明细", "memory"],
    ["storage", "存储与RAID", "raid"],
    ["nic", "网卡与光模块", "net"],
    ["oob", "带外管理口", "oob"],
    ["bios", `BIOS设置 (${annotatedBios.length})`, "firmware"],
    ["acct", `BMC用户 (${bmcUsers.length})`, "acct"],
    ["diag", "PCIe与诊断", "pci"],
  ];

  const navHtml =
    `<nav class="insp-nav">` +
    navItems
      .map(([sec, label, hwtab], idx) =>
        standalone
          ? `<a href="#sec-${sec}" data-sec="sec-${sec}" class="${idx === 0 ? "active" : ""}">${esc(label)}</a>`
          : `<button type="button" data-sec="sec-${sec}" data-hwtab="${hwtab}" class="${idx === 0 ? "active" : ""}">${esc(label)}</button>`
      )
      .join("") +
    `</nav>`;

  const actionBtns = standalone
    ? forPrint
      ? ""
      : `<div class="insp-actions no-print">` +
        `<button type="button" onclick="window.print()" style="padding:5px 12px;border:1px solid #93c5fd;background:#fff;color:#1e40af;border-radius:4px;cursor:pointer;font-weight:600">导出 / 打印 PDF</button>` +
        `</div>`
    : `<div class="insp-actions">` +
      `<button id="rescanOne">重新扫描</button>` +
      `<button id="reloadOne">刷新详情</button>` +
      `<button id="exportStandaloneHtml" class="primary">导出 HTML 报告</button>` +
      `<button id="exportPdfOne" class="primary">导出 PDF 报告</button>` +
      `<button id="reportOne">更多导出格式</button>` +
      `</div>`;

  // In exported reports (standalone/PDF), omit temporary PXE DHCP IP from the prominent title banner
  const bannerSubHtml = standalone
    ? `<span>机型: <b>${esc(profile.name)}</b></span>` +
      `<span>BMC IP: <code>${esc(bmcIp)}</code></span>` +
      `<span>BIOS: <code>${esc(clean(i.bios_version))}</code></span>` +
      `<span>采集时间: ${esc(i.scan_received ? date(i.scan_received) : "—")}</span>`
    : `<span>机型: <b>${esc(profile.name)}</b></span>` +
      `<span>BMC IP: <code>${esc(bmcIp)}</code></span>` +
      badge(d) +
      `<span id="scanStamp">${scanLabel(d, i)}</span>` +
      `<span class="insp-mu insp-pxe-ip">PXE 临时 IP: <code>${esc(clean(d.ip))}</code></span>`;

  return (
    `<div class="insp-report insp-shell">` +
    `<div class="insp-banner"><div>` +
    `<h2>服务器资产与硬件巡检报告 - 序列号: ${esc(clean(d.serial))}</h2>` +
    `<div class="insp-banner-sub">${bannerSubHtml}</div></div>${actionBtns}</div>` +
    navHtml +
    `<div class="insp-body" id="hwBody">` +
    globalBaselineBar +
    overviewSec +
    cpuSec +
    memSec +
    storageSec +
    nicSec +
    oobSec +
    biosSec +
    acctSec +
    diagSec +
    `</div></div>`
  );
}

// Embedded filter script used both in Live UI and Standalone Offline HTML reports
function bindBiosFilters(root) {
  const searchEl = root.querySelector("#inspBiosSearch");
  const diffEl = root.querySelector("#inspOnlyDiff");
  const nonDefEl = root.querySelector("#inspOnlyNonDef");
  const catsEl = root.querySelector("#inspBiosCats");
  const gridEl = root.querySelector("#inspBiosGrid");
  const keyWrap = root.querySelector("#inspKeyBiosWrap");
  const countEl = root.querySelector("#inspBiosCount");
  if (!gridEl) return;
  let activeCat = "全部";

  function apply() {
    const q = (searchEl?.value || "").trim().toLowerCase();
    const onlyDiff = Boolean(diffEl?.checked);
    const onlyNonDef = Boolean(nonDefEl?.checked);
    let shown = 0;
    const cards = gridEl.querySelectorAll(".bios-item");
    cards.forEach((card) => {
      const catOk =
        activeCat === "全部"
          ? true
          : activeCat === "★ 关键参数"
            ? card.dataset.bkey === "1"
            : card.dataset.bcat === activeCat;
      const diffOk = !onlyDiff || card.dataset.bdiff === "1";
      const nonDefOk = !onlyNonDef || card.dataset.bnondef === "1";
      const qOk = !q || (card.dataset.bsearch || "").includes(q);
      const vis = catOk && diffOk && nonDefOk && qOk;
      card.hidden = !vis;
      if (vis) shown++;
    });
    if (keyWrap) {
      keyWrap.hidden = Boolean(q || onlyDiff || onlyNonDef || activeCat !== "全部");
    }
    if (countEl) countEl.textContent = `显示 ${shown} / ${cards.length} 项`;
  }

  if (searchEl) searchEl.oninput = apply;
  if (diffEl) diffEl.onchange = apply;
  if (nonDefEl) nonDefEl.onchange = apply;
  if (catsEl) {
    catsEl.querySelectorAll("button[data-cat]").forEach((btn) => {
      btn.onclick = () => {
        activeCat = btn.dataset.cat;
        catsEl.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b === btn));
        apply();
      };
    });
  }
  apply();
}

function bindNavScrollSpy(root, scrollEl) {
  const nav = root.querySelector(".insp-nav");
  if (!nav) return;
  const items = Array.from(nav.querySelectorAll("[data-sec]"));
  if (!items.length) return;
  const pairs = items
    .map((el) => ({ el, sec: root.querySelector("#" + el.dataset.sec) }))
    .filter((p) => p.sec);
  if (!pairs.length) return;

  const isWin = !scrollEl || scrollEl === window || scrollEl === document;
  const setActive = (targetEl) => {
    items.forEach((b) => b.classList.toggle("active", b === targetEl));
  };

  let ticking = false;
  const update = () => {
    ticking = false;
    const navH = nav.getBoundingClientRect().height || 36;
    const containerTop = isWin ? 0 : scrollEl.getBoundingClientRect().top;
    const threshold = containerTop + navH + 20;
    const atBottom = isWin
      ? window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 8
      : scrollEl.scrollTop + scrollEl.clientHeight >= scrollEl.scrollHeight - 8;
    if (atBottom) {
      setActive(pairs[pairs.length - 1].el);
      return;
    }
    let current = pairs[0];
    for (const p of pairs) {
      if (p.sec.getBoundingClientRect().top <= threshold) {
        current = p;
      } else {
        break;
      }
    }
    setActive(current.el);
  };

  const onScroll = () => {
    if (!ticking) {
      ticking = true;
      requestAnimationFrame(update);
    }
  };

  if (isWin) {
    window.addEventListener("scroll", onScroll, { passive: true });
  } else {
    scrollEl.onscroll = onScroll;
  }

  items.forEach((el) => {
    el.onclick = (e) => {
      if (el.tagName === "A") e.preventDefault();
      setActive(el);
      const target = root.querySelector("#" + el.dataset.sec);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    };
  });
  update();
}

function buildStandaloneInspectionHtml(d, i, baseline = null, opts = {}) {
  const profile = detectDeviceProfile(i);
  const forPrint = Boolean(opts.forPrint);
  const title = `服务器资产与硬件巡检报告 - ${clean(profile?.name || i.model)} - 序列号: ${clean(d.serial)}`;
  const bodyHtml = renderInspectionReportHtml(d, i, { standalone: true, forPrint, baseline });
  const inlineJs = forPrint
    ? ""
    : `<script>(${bindBiosFilters.toString()})(document);(${bindNavScrollSpy.toString()})(document,window);<\/script>`;
  return (
    `<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n` +
    `<meta name="viewport" content="width=device-width,initial-scale=1.0">\n` +
    `<title>${esc(title)}</title>\n<style>\n` +
    `*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:${forPrint ? "#fff" : "#f8f9fa"}}\n` +
    INSP_REPORT_CSS +
    `\nfooter.insp-ft{text-align:center;color:#6b7280;font-size:11px;padding:12px;border-top:1px solid #e5e7eb;margin-top:20px}\n` +
    `</style>\n</head>\n<body>\n` +
    bodyHtml +
    `\n<footer class="insp-ft">由 PXE Fleet 分机型硬件与 SCELNX_64 巡检系统生成 · ${esc(new Date().toLocaleString())}</footer>\n` +
    `${inlineJs}\n</body>\n</html>`
  );
}

function buildBatchPrintInspectionHtml(ds) {
  const title =
    ds.length === 1
      ? `巡检报告-${clean(ds[0].serial || "server")}`
      : `PXE-硬件巡检报告-${ds.length}台`;
  const sections = ds
    .map((d, idx) => {
      const inv = asObj(d.inventory);
      const base = arr(d.baselines).find((b) => b.is_default) || null;
      const html = renderInspectionReportHtml(d, inv, { standalone: true, forPrint: true, baseline: base });
      return idx < ds.length - 1 ? `${html}<div class="insp-page-break"></div>` : html;
    })
    .join("\n");
  return (
    `<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n` +
    `<title>${esc(title)}</title>\n<style>\n` +
    `*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:#fff}\n` +
    INSP_REPORT_CSS +
    `\nfooter.insp-ft{text-align:center;color:#6b7280;font-size:11px;padding:10px;border-top:1px solid #e5e7eb;margin-top:14px}\n` +
    `</style>\n</head>\n<body>\n` +
    sections +
    `\n<footer class="insp-ft">由 PXE Fleet 分机型硬件与 SCELNX_64 巡检系统生成 · ${esc(new Date().toLocaleString())}</footer>\n` +
    `</body>\n</html>`
  );
}

function printHtmlAsPdf(html, suggestedFileTitle = "硬件巡检报告") {
  const prevTitle = document.title;
  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden";
  document.body.appendChild(frame);
  const cleanup = () => {
    document.title = prevTitle;
    setTimeout(() => frame.remove(), 800);
  };
  frame.onload = () => {
    try {
      document.title = suggestedFileTitle;
      const win = frame.contentWindow;
      if (win) {
        win.onafterprint = cleanup;
        win.focus();
        setTimeout(() => {
          win.print();
          setTimeout(cleanup, 3000);
        }, 120);
      } else {
        cleanup();
      }
    } catch (err) {
      cleanup();
      throw err;
    }
  };
  const doc = frame.contentDocument || frame.contentWindow?.document;
  if (doc) {
    doc.open();
    doc.write(html);
    doc.close();
  }
}

// Override displayHardware with the new full-width inspection viewer
displayHardware = function (row, active = "overview", selectedBaselineId = null) {
  const i = asObj(row.inventory);
  const baselines = arr(row.baselines);
  let activeBaseline =
    selectedBaselineId === ""
      ? null
      : baselines.find((b) => String(b.id) === String(selectedBaselineId)) ||
        baselines.find((b) => b.is_default) ||
        null;

  modal(
    `<h2>硬件巡检报告 · 序列号: ${esc(clean(row.serial))}</h2>` +
      renderInspectionReportHtml(row, i, {
        standalone: false,
        baseline: activeBaseline,
        baselines,
      }),
    true
  );

  const root = $("dialogContent");
  bindBiosFilters(root);
  bindNavScrollSpy(root, root);

  if (active && active !== "overview") {
    const matchBtn = root.querySelector(`.insp-nav button[data-hwtab="${active}"]`);
    if (matchBtn) matchBtn.click();
  }

  if ($("reloadOne")) $("reloadOne").onclick = () => detail(row, active);
  if ($("rescanOne"))
    $("rescanOne").onclick = safe(async () => {
      await requestScan([row.id]);
      await detail(row, active);
    });
  if ($("reportOne")) $("reportOne").onclick = () => report([row]);
  if ($("exportStandaloneHtml")) {
    $("exportStandaloneHtml").onclick = () => {
      const html = buildStandaloneInspectionHtml(row, i, activeBaseline);
      const safeSn = String(row.serial || row.ip).replace(/[^A-Za-z0-9._-]/g, "_");
      downloadFile(`巡检报告-${safeSn}.html`, html, "text/html;charset=utf-8");
    };
  }
  if ($("exportPdfOne")) {
    $("exportPdfOne").onclick = safe(() => {
      const safeSn = String(row.serial || "server").replace(/[^A-Za-z0-9._-]/g, "_");
      const html = buildStandaloneInspectionHtml(row, i, activeBaseline, { forPrint: true });
      printHtmlAsPdf(html, `巡检报告-${safeSn}`);
    });
  }

  const onBaselineChange = (val, sectionTab) => {
    displayHardware(row, sectionTab, val);
  };
  if ($("inspTopBaselineSel")) {
    $("inspTopBaselineSel").onchange = (e) => onBaselineChange(e.target.value, "overview");
  }
  if ($("inspBaselineSel")) {
    $("inspBaselineSel").onchange = (e) => onBaselineChange(e.target.value, "firmware");
  }

  const doSaveBaseline = safe(async () => {
    const profile = detectDeviceProfile(i);
    const defName = `${profile?.name || "机型"}-标准基线-${i.bios_version || "v1"}`;
    const name = prompt(
      `将该设备 (SN: ${row.serial}) 当前全套配置保存为「${profile?.name}」黄金基线\n（含整机/RAID/硬盘/网卡固件、RAID 组策略与 BootDrive/FDO、BIOS 参数）：\n请输入基线名称：`,
      defName
    );
    if (!name) return;
    const setDef = confirm("是否同时设为该机型的默认对比基线？");
    await api("bios-baseline", {
      op: "save",
      device_id: row.id,
      name: name.trim(),
      set_default: setDef,
    });
    const [fresh] = await hwCall([row.id]);
    fresh.received = performance.now();
    displayHardware(fresh, active);
  });
  if ($("inspTopSaveBaseline")) $("inspTopSaveBaseline").onclick = doSaveBaseline;
  if ($("inspSaveBaseline")) $("inspSaveBaseline").onclick = doSaveBaseline;
};

// Upgrade report() HTML/PDF export
const _legacyReport = report;
report = function (ds) {
  const supported = ds.filter((d) => detectDeviceProfile(asObj(d.inventory)));
  const all = reportRows(ds),
    names = [...all.keys()];
  modal(
    `<h2>导出硬件巡检报告 · ${ds.length} 台</h2>` +
      (supported.length < ds.length
        ? `<div class="insp-warn" style="font-size:12px">注意：其中 ${ds.length - supported.length} 台设备非中科可控 R6240H0 / 曙光 H620-G30，仅包含基础登记信息。</div>`
        : "") +
      `<label>导出格式</label><select id="fmt9">` +
      `<option value="insp_html">巡检报告离线 HTML（推荐 · 可视化卡片与搜索，不含 PXE 临时 IP 标题）</option>` +
      `<option value="insp_pdf">巡检报告 PDF（浏览器虚拟打印 / 另存为 PDF）</option>` +
      `<option value="xlsx">Excel 工作簿 (.xlsx)</option>` +
      `<option value="csv">CSV 表格</option>` +
      `<option value="json">JSON 结构化数据</option>` +
      `<option value="zip">原始采集 JSON 压缩包 (.zip)</option>` +
      `</select>` +
      `<label>分类范围（仅表格/JSON 适用）</label><select id="scope9" disabled><option value="">全部分类</option>${names
        .map((n) => `<option>${esc(n)}</option>`)
        .join("")}</select>` +
      `<p class="hw-muted">• <b>离线 HTML</b>：单台直接下载独立 HTML，多台自动打包为每台一份 <code>巡检报告-序列号.html</code> 的 ZIP。<br>` +
      `• <b>PDF 导出</b>：自动展开折叠明细并调用浏览器虚拟打印（在打印对话框中目标打印机选择「另存为 PDF」即可）。</p>` +
      `<button id="save" class="primary">立即导出</button>`
  );
  $("fmt9").onchange = () => {
    $("scope9").disabled = ["zip", "insp_html", "insp_pdf"].includes($("fmt9").value);
  };
  $("save").onclick = safe(() => {
    const fmt = $("fmt9").value;
    if (fmt === "insp_pdf") {
      const title =
        ds.length === 1
          ? `巡检报告-${String(ds[0].serial || "server").replace(/[^A-Za-z0-9._-]/g, "_")}`
          : `PXE-硬件巡检报告-${ds.length}台`;
      const html = buildBatchPrintInspectionHtml(ds);
      $("modal").close();
      printHtmlAsPdf(html, title);
      return;
    }
    if (fmt === "insp_html") {
      if (ds.length === 1) {
        const d = ds[0],
          inv = asObj(d.inventory),
          base = arr(d.baselines).find((b) => b.is_default) || null;
        const safeSn = String(d.serial || d.ip).replace(/[^A-Za-z0-9._-]/g, "_");
        downloadFile(
          `巡检报告-${safeSn}.html`,
          buildStandaloneInspectionHtml(d, inv, base),
          "text/html;charset=utf-8"
        );
      } else {
        const bundle = {};
        ds.forEach((d, idx) => {
          const inv = asObj(d.inventory),
            base = arr(d.baselines).find((b) => b.is_default) || null;
          const safeSn = String(d.serial || d.ip || idx + 1).replace(/[^A-Za-z0-9._-]/g, "_");
          bundle[`巡检报告-${safeSn}.html`] = buildStandaloneInspectionHtml(d, inv, base);
        });
        downloadFile(`PXE-硬件巡检报告-${ds.length}台.zip`, zipped(bundle), "application/zip");
      }
      $("modal").close();
      return;
    }
    const key = $("scope9").value,
      groups = key ? new Map([[key, all.get(key)]]) : all;
    const file = "PXE-" + (key && fmt !== "zip" ? key : "Hardware") + "-" + ds.length + "." + fmt;
    const raw = ds.map((d) => ({ id: d.id, ip: d.ip, serial: d.serial, inventory: asObj(d.inventory) }));
    let body;
    if (fmt === "xlsx") body = xlsx(groups);
    if (fmt === "csv")
      body =
        "\uFEFF" +
        [...groups]
          .map(([name, rows]) => rows.map((row) => [name, ...row].map(csvCell).join(",")).join("\r\n"))
          .join("\r\n\r\n");
    if (fmt === "json") body = JSON.stringify({ groups: Object.fromEntries(groups), raw: key ? undefined : raw }, null, 2);
    if (fmt === "zip")
      body = zipped(Object.fromEntries(raw.map((r, n) => ["device-" + (n + 1) + ".json", JSON.stringify(r, null, 2)])));
    downloadFile(
      file,
      body,
      {
        csv: "text/csv;charset=utf-8",
        json: "application/json",
        zip: "application/zip",
        xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      }[fmt]
    );
    $("modal").close();
  });
};

// Multi-Dimensional Hardware, RAID & BIOS Golden Baseline Manager Modal
const openBaselineManager = safe(async () => {
  const data = await api("bios-baseline", { op: "list" });
  const profiles = arr(data.supported_models);
  const list = arr(data.baselines);
  const candidateDevs = (state.devices || []).filter((d) => detectDeviceProfile(asObj(d.inventory)));

  modal(
    `<h2>机型黄金基线管理（固件 / RAID / BIOS）</h2>` +
      `<div class="insp-report"><div class="insp-body" style="padding:12px 14px">` +
      `<div class="insp-sub">支持为 <b>${esc(profiles.map((p) => p.display_name).join("、"))}</b> 建立全维度黄金基线（涵盖 <b>BIOS / BMC / CPLD 固件、RAID 卡固件与 BootDrive/FDO 配置、RAID 组读写策略、硬盘固件、网卡固件</b> 及 <b>BIOS 参数</b>）。单机巡检与多机验收时自动高亮所有偏离项。</div>` +
      `<section class="insp-sec"><h3>从已采集设备新建/更新基线</h3>` +
      (candidateDevs.length
        ? `<div class="bios-bar"><div class="bios-bar-row">` +
          `<select id="bmDevice">${candidateDevs
            .map((d) => {
              const inv = asObj(d.inventory);
              const p = detectDeviceProfile(inv);
              return `<option value="${esc(d.id)}">${esc(p.name)} · SN:${esc(d.serial)} (BIOS:${esc(clean(inv.bios_version))} · ${esc(d.ip)})</option>`;
            })
            .join("")}</select>` +
          `<input type="text" id="bmName" placeholder="基线名称，如 R6240H0-虚拟化生产基线" style="flex:1">` +
          `<label><input type="checkbox" id="bmDef" checked> 设为该机型默认基线</label>` +
          `<button id="bmSave" class="primary">保存为黄金基线</button>` +
          `</div></div>`
        : `<p class="insp-mu">当前列表暂无已注册的中科可控 R6240H0 或曙光 H620-G30 设备。</p>`) +
      `</section>` +
      `<section class="insp-sec"><h3>已保存的机型基线 (${list.length})</h3>` +
      inspTable(
        ["适配机型", "基线名称", "样本 SN", "样本 BIOS 版本", "固件 & RAID 项数", "BIOS 参数项数", "状态", "创建时间", "操作"],
        list.map((b) => {
          const pName = profiles.find((p) => p.profile_id === b.profile_id)?.display_name || b.profile_id;
          return [
            `<span class="bdg bdg-bl">${esc(pName)}</span>`,
            `<b>${esc(b.name)}</b>`,
            `<code>${esc(clean(b.source_serial))}</code>`,
            `<code>${esc(clean(b.bios_version))}</code>`,
            esc(String(b.component_count ?? 0)),
            esc(String(b.item_count)),
            b.is_default ? `<span class="bdg bdg-gn">默认基线</span>` : `<span class="bdg bdg-gy">备选</span>`,
            esc(date(b.created)),
            (!b.is_default ? `<button data-bm-def="${b.id}">设为默认</button> ` : `<button data-bm-clear="${b.id}">取消默认</button> `) +
              `<button class="danger" data-bm-del="${b.id}">删除</button>`,
          ];
        })
      ) +
      `</section></div></div>`,
    true
  );

  if ($("bmSave")) {
    $("bmSave").onclick = safe(async () => {
      const devId = $("bmDevice").value;
      const name = $("bmName").value.trim();
      if (!name) throw Error("请输入基线名称");
      await api("bios-baseline", {
        op: "save",
        device_id: devId,
        name,
        set_default: $("bmDef").checked,
      });
      return openBaselineManager();
    });
  }
  const root = $("dialogContent");
  root.querySelectorAll("[data-bm-def]").forEach((btn) => {
    btn.onclick = safe(async () => {
      await api("bios-baseline", { op: "set_default", id: Number(btn.dataset.bmDef) });
      return openBaselineManager();
    });
  });
  root.querySelectorAll("[data-bm-clear]").forEach((btn) => {
    btn.onclick = safe(async () => {
      await api("bios-baseline", { op: "set_default", id: Number(btn.dataset.bmClear), clear: true });
      return openBaselineManager();
    });
  });
  root.querySelectorAll("[data-bm-del]").forEach((btn) => {
    btn.onclick = safe(async () => {
      if (!confirm("确认删除该黄金基线？")) return;
      await api("bios-baseline", { op: "delete", id: Number(btn.dataset.bmDel) });
      return openBaselineManager();
    });
  });
});

// Multi-Device Firmware, RAID Policy/Config & BIOS Diff Matrix Modal
const openMultiCompare = safe(async (initialBaselineId = null) => {
  const candidateDevs = (state.devices || []).filter((d) => detectDeviceProfile(asObj(d.inventory)));
  let targetIds = [...selected].filter((id) => candidateDevs.some((d) => d.id === id));
  if (!targetIds.length) targetIds = candidateDevs.map((d) => d.id).slice(0, 20);
  if (!targetIds.length) {
    throw Error("当前没有已适配的中科可控 R6240H0 或曙光 H620-G30 设备可供对比");
  }

  const [meta, cmp] = await Promise.all([
    api("bios-baseline", { op: "list" }),
    api("bios-baseline", {
      op: "compare",
      ids: targetIds,
      ...(initialBaselineId ? { baseline_id: Number(initialBaselineId) } : {}),
    }),
  ]);

  const devs = arr(cmp.devices);
  const base = cmp.baseline;
  const sum = cmp.summary || {};
  const compRows = arr(cmp.component_rows);
  const biosRows = arr(cmp.bios_rows);
  const compDiffCnt = sum.diff_component_keys ?? sum.diff_firmware_keys ?? 0;
  const devCols = devs.map((d, idx) => {
    const totDev = sum.per_device_total_deviations?.[idx] ?? sum.per_device_deviations?.[idx] ?? 0;
    return `SN:${d.serial}${base ? ` [偏离:${totDev}]` : ""}`;
  });
  const compCols = ["核查类别", "配置 / 固件项", ...(base ? [`黄金基线 (${base.name})`] : []), ...devCols, "一致性"];
  const biosCols = ["BIOS 参数", "中文释义 / 分类", ...(base ? [`基线 (${base.name})`] : []), ...devCols, "状态"];
  const compCats = ["全部", ...new Set(compRows.map((r) => r.category))];

  modal(
    `<h2>多机固件、RAID 策略与 BIOS 一致性核查 · ${devs.length} 台</h2>` +
      `<div class="insp-report insp-shell"><div class="insp-banner"><div>` +
      `<h2>跨设备全维度黄金基线比对矩阵（共 ${devs.length} 台已适配服务器）</h2>` +
      `<div class="insp-banner-sub">` +
      `<span>固件 / RAID / 网卡 / 硬盘差异项: <b>${compDiffCnt} / ${compRows.length}</b></span>` +
      `<span>BIOS 差异/偏离项: <b>${sum.diff_bios_keys || 0} / ${sum.total_bios_keys || 0}</b></span>` +
      `</div></div>` +
      `<div class="insp-actions">` +
      `<label style="font-size:12px">参照基线: <select id="cmpBaseSel"><option value="">— 自动 / 无基线 —</option>` +
      arr(meta.baselines)
        .map(
          (b) =>
            `<option value="${b.id}" ${base && base.id === b.id ? "selected" : ""}>[${esc(b.profile_id)}] ${esc(b.name)}${b.is_default ? " (默认)" : ""}</option>`
        )
        .join("") +
      `</select></label>` +
      `<button id="cmpExportCsv" class="primary">导出对比 CSV</button>` +
      `<button id="cmpExportPdf" class="primary">导出对比 PDF</button>` +
      `</div></div>` +
      `<div class="insp-body" id="cmpPrintBody">` +
      `<section class="insp-sec"><h3>1. 整机固件、RAID 卡固件与配置 (BootDrive/FDO)、RAID 组策略、硬盘与网卡固件对比 (${compRows.length} 项)</h3>` +
      `<div class="bios-bar"><div class="bios-bar-row">` +
      `<input type="search" id="cmpCompSearch" placeholder="搜索固件 / RAID / BootDrive / FDO / 硬盘 / 网卡型号...">` +
      `<label><input type="checkbox" id="cmpCompOnlyDiff"> 仅显示差异/偏离项 (${compDiffCnt})</label>` +
      `<span class="insp-mu" id="cmpCompCount"></span>` +
      `</div><div class="bios-cats" id="cmpCompCats">` +
      compCats
        .map((c, idx) => `<button type="button" data-ccat="${esc(c)}" class="${idx === 0 ? "active" : ""}">${esc(c)}</button>`)
        .join("") +
      `</div></div>` +
      `<div class="insp-scroll"><table class="insp-dt" id="cmpCompTable"><thead><tr>` +
      compCols.map((c) => `<th>${esc(c)}</th>`).join("") +
      `</tr></thead><tbody>` +
      (compRows.length
        ? compRows
            .map(
              (r) =>
                `<tr class="${r.has_diff ? "diff-row" : ""}" data-ccat="${esc(r.category)}" data-cdiff="${r.has_diff ? "1" : "0"}" data-csearch="${esc(
                  `${r.category} ${r.key} ${r.values.join(" ")}`.toLowerCase()
                )}">` +
                `<td><span class="bdg bdg-bl">${esc(r.category)}</span></td>` +
                `<td class="wrap"><b>${esc(r.key)}</b></td>` +
                (base ? `<td><code>${esc(r.baseline || "—")}</code></td>` : "") +
                r.values
                  .map(
                    (v, idx) =>
                      `<td><code>${esc(v)}</code>${r.mismatches?.[idx] ? ` <span class="bdg bdg-yl">≠基线</span>` : ""}</td>`
                  )
                  .join("") +
                `<td>${r.has_diff ? `<span class="bdg bdg-yl">存在差异</span>` : `<span class="bdg bdg-gn">一致</span>`}</td>` +
                `</tr>`
            )
            .join("")
        : `<tr><td colspan="${compCols.length}" class="insp-mu">暂无固件或 RAID 组件数据</td></tr>`) +
      `</tbody></table></div></section>` +
      `<section class="insp-sec"><h3>2. BIOS 参数对比矩阵 (${biosRows.length} 项)</h3>` +
      `<div class="bios-bar"><div class="bios-bar-row">` +
      `<input type="search" id="cmpSearch" placeholder="搜索 BIOS 参数名 / 中文释义...">` +
      `<label><input type="checkbox" id="cmpOnlyDiff" ${sum.diff_bios_keys > 0 ? "checked" : ""}> 仅显示差异/偏离项 (${sum.diff_bios_keys})</label>` +
      `<label><input type="checkbox" id="cmpOnlyKey"> 仅显示关键参数</label>` +
      `<span class="insp-mu" id="cmpCount"></span>` +
      `</div></div>` +
      `<div class="insp-scroll"><table class="insp-dt" id="cmpBiosTable"><thead><tr>` +
      biosCols.map((c) => `<th>${esc(c)}</th>`).join("") +
      `</tr></thead><tbody>` +
      biosRows
        .map(
          (r) =>
            `<tr class="${r.has_diff ? "diff-row" : ""}" data-cdiff="${r.has_diff ? "1" : "0"}" data-ckey="${r.is_key ? "1" : "0"}" data-csearch="${esc(
              `${r.key} ${r.zh_label} ${r.category}`.toLowerCase()
            )}">` +
            `<td><code>${esc(r.key)}</code></td>` +
            `<td>${r.zh_label ? `<b>${esc(r.zh_label)}</b> · ` : ""}<span class="insp-mu">${esc(r.category)}</span></td>` +
            (base ? `<td>${statusBdg(r.baseline)}</td>` : "") +
            r.values
              .map((v, idx) => `<td>${statusBdg(v)}${r.mismatches?.[idx] ? ` <span class="bdg bdg-yl">≠基线</span>` : ""}</td>`)
              .join("") +
            `<td>${r.has_diff ? `<span class="bdg bdg-yl">不一致</span>` : `<span class="bdg bdg-gn">一致</span>`}</td>` +
            `</tr>`
        )
        .join("") +
      `</tbody></table></div></section></div></div>`,
    true
  );

  const root = $("dialogContent");
  let activeCompCat = "全部";
  const applyCompFilter = () => {
    const q = ($("cmpCompSearch")?.value || "").trim().toLowerCase();
    const onlyDiff = Boolean($("cmpCompOnlyDiff")?.checked);
    const rows = root.querySelectorAll("#cmpCompTable tbody tr[data-ccat]");
    let shown = 0;
    rows.forEach((trEl) => {
      const catOk = activeCompCat === "全部" || trEl.dataset.ccat === activeCompCat;
      const ok = catOk && (!onlyDiff || trEl.dataset.cdiff === "1") && (!q || (trEl.dataset.csearch || "").includes(q));
      trEl.hidden = !ok;
      if (ok) shown++;
    });
    if ($("cmpCompCount")) $("cmpCompCount").textContent = `显示 ${shown} / ${rows.length} 项`;
  };
  if ($("cmpCompSearch")) $("cmpCompSearch").oninput = applyCompFilter;
  if ($("cmpCompOnlyDiff")) $("cmpCompOnlyDiff").onchange = applyCompFilter;
  if ($("cmpCompCats")) {
    $("cmpCompCats")
      .querySelectorAll("button[data-ccat]")
      .forEach((btn) => {
        btn.onclick = () => {
          activeCompCat = btn.dataset.ccat;
          $("cmpCompCats")
            .querySelectorAll("button")
            .forEach((b) => b.classList.toggle("active", b === btn));
          applyCompFilter();
        };
      });
  }
  applyCompFilter();

  const applyFilter = () => {
    const q = ($("cmpSearch")?.value || "").trim().toLowerCase();
    const onlyDiff = Boolean($("cmpOnlyDiff")?.checked);
    const onlyKey = Boolean($("cmpOnlyKey")?.checked);
    const rows = root.querySelectorAll("#cmpBiosTable tbody tr");
    let shown = 0;
    rows.forEach((trEl) => {
      const ok =
        (!onlyDiff || trEl.dataset.cdiff === "1") &&
        (!onlyKey || trEl.dataset.ckey === "1") &&
        (!q || (trEl.dataset.csearch || "").includes(q));
      trEl.hidden = !ok;
      if (ok) shown++;
    });
    if ($("cmpCount")) $("cmpCount").textContent = `显示 ${shown} / ${rows.length} 项`;
  };
  if ($("cmpSearch")) $("cmpSearch").oninput = applyFilter;
  if ($("cmpOnlyDiff")) $("cmpOnlyDiff").onchange = applyFilter;
  if ($("cmpOnlyKey")) $("cmpOnlyKey").onchange = applyFilter;
  applyFilter();

  if ($("cmpBaseSel")) {
    $("cmpBaseSel").onchange = (e) => openMultiCompare(e.target.value || null);
  }
  if ($("cmpExportCsv")) {
    $("cmpExportCsv").onclick = () => {
      const lines = [];
      lines.push(compCols.map(csvCell).join(","));
      for (const r of compRows) {
        const row = [
          r.category,
          r.key,
          ...(base ? [r.baseline] : []),
          ...r.values,
          r.has_diff ? "不一致" : "一致",
        ];
        lines.push(row.map(csvCell).join(","));
      }
      lines.push("");
      lines.push(biosCols.map(csvCell).join(","));
      for (const r of biosRows) {
        const row = [
          r.key,
          [r.zh_label, r.category].filter(Boolean).join(" / "),
          ...(base ? [r.baseline] : []),
          ...r.values,
          r.has_diff ? "不一致" : "一致",
        ];
        lines.push(row.map(csvCell).join(","));
      }
      downloadFile(`PXE-全维度基线对比-${devs.length}台.csv`, "\uFEFF" + lines.join("\r\n"), "text/csv;charset=utf-8");
    };
  }
  if ($("cmpExportPdf")) {
    $("cmpExportPdf").onclick = safe(() => {
      const shell = root.querySelector(".insp-report");
      if (!shell) return;
      const html =
        `<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="UTF-8">\n` +
        `<title>PXE-多机基线比对-${devs.length}台</title>\n<style>\n` +
        `*{box-sizing:border-box}[hidden]{display:none!important}body{margin:0;background:#fff}\n` +
        INSP_REPORT_CSS +
        `</style>\n</head>\n<body>\n${shell.outerHTML}\n</body>\n</html>`;
      printHtmlAsPdf(html, `PXE-多机基线比对-${devs.length}台`);
    });
  }
});

document.addEventListener(
  "click",
  safe(async (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-baselines")) return openBaselineManager();
    if (b.hasAttribute("data-compare")) return openMultiCompare();
  })
);
