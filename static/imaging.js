let diskTab=false;
function imageTabs(){
 return '<div class="toolbar"><button data-img="live" class="'+(!diskTab?'primary':'')+'">启动镜像</button><button data-img="disk" class="'+(diskTab?'primary':'')+'">磁盘镜像</button></div>'
}
document.addEventListener("click",e=>{if(e.target.dataset.img){diskTab=e.target.dataset.img==="disk";render()}});
const gib=n=>(n/2**30).toFixed(2)+" GiB";
async function diskList(){
 const box=$("diskList"),data=await api("imaging");
 if(!box.isConnected)return;
 const {devices,images,incoming,task}=data;
 box.innerHTML='<div class="toolbar"><button id="capture" class="primary">＋ 抓取整盘</button><button id="diskRefresh">刷新</button><button id="diskJobs">执行记录</button>剩余 '+gib(data.free)+'　'+esc([task.name,task.op,task.status].filter(Boolean).join(" · "))+'</div>'+
 table(["原生镜像","来源机型","架构","启动","源盘","占用","操作"],images.map((x,i)=>tr([esc(x.image),esc(x.machine||x.model),esc(x.arch),x.efi?"UEFI":"BIOS",gib(x.size),gib(x.bytes),["属性","校验","导出","还原"].map(t=>'<button data-cz="'+i+'">'+t+'</button>').join(" ")])))+
 '<div class="toolbar"><b>待入库</b>　抓取成功或复制原生目录至 disk-images/incoming 后，校验入库。导出至 disk-images/export。</div>'+
 table(["目录","操作"],incoming.map((n,i)=>tr([esc(n),'<button data-ingest="'+i+'">校验入库</button>'])))+
 '<div class="toolbar"><b>在线设备</b>　请使用已添加磁盘克隆工具的 Live OS，等待完整扫描。</div>'+
 table(["IP","整机 SN","机型","工具","磁盘"],devices.map(d=>tr([esc(d.ip),esc(d.serial),esc(d.model),d.clone.ready?"就绪":esc(d.clone.error||"缺少工具"),(d.clone.disks||[]).length])));
 $("diskRefresh").onclick=safe(diskList);$("diskJobs").onclick=()=>gotoPage("jobs");
 $("capture").onclick=()=>diskPlan(devices,null);
 box.querySelectorAll("[data-cz]").forEach(btn=>btn.onclick=safe(async()=>{
   const x=images[btn.dataset.cz];
   if(btn.textContent==="属性")return modal('<h2>磁盘镜像属性</h2><pre>'+esc(JSON.stringify(x,null,2))+'</pre>');
   if(btn.textContent==="还原")return diskPlan(devices,x);
   await api("imaging",{op:btn.textContent==="导出"?"export":"verify",image:x.image});await diskList()
 }));
 box.querySelectorAll("[data-ingest]").forEach(btn=>btn.onclick=()=>{
   const image=incoming[btn.dataset.ingest];
   modal('<h2>校验入库 · '+esc(image)+'</h2><p>仅导入可信、完整的单盘目录。外部镜像需指定原系统参数，抓取记录优先。</p><select id="diskArch"><option>x86_64</option><option>aarch64</option></select><select id="diskBoot"><option>UEFI</option><option>BIOS</option></select><button id="save">开始入库</button>');
   $("save").onclick=safe(async()=>{await api("imaging",{op:"import",image,arch:$("diskArch").value,efi:$("diskBoot").value==="UEFI"});$("modal").close();await diskList()})
 });
}
function diskPlan(devices,x){
 const list=[];
 for(const d of devices)for(const disk of d.clone.disks||[]){
   const i=d.clone;
   const reason=!i.ready?"缺少工具":disk.unsafe?"占用或身份异常":i.disks.filter(a=>a.uid===disk.uid).length!==1?"重复标识":
   x&&(disk.size<x.size||disk["log-sec"]!==x["log-sec"]||i.efi!==x.efi||i.arch!==x.arch)?"不兼容":x&&x.machine!==d.model?"异机型 · 检查驱动":"可选";
   list.push({d,disk,reason})
 }
 modal('<h2>'+(x?'还原 · '+esc(x.image):'抓取整盘')+'</h2>'+
 (x?'<p style="color:#a00">选中磁盘上的分区和数据将被覆盖。请核对整机 SN、磁盘标识、驱动及启动模式。不会重建 RAID。每台限选一块盘。</p><label>同时还原台数</label><select id="parallel"><option>1</option><option>2</option><option>3</option><option>4</option></select>':'<label>镜像名称</label><input id="diskName" placeholder="Debian13-base">')+
 table(["选择","设备 / SN","机型","当前盘","WWN / SN","容量","检查"],list.map(({d,disk,reason},i)=>tr(['<input type="'+(x?"checkbox":"radio")+'" name="diskPick" value="'+i+'" '+(/^(可选|异机型)/.test(reason)?"":"disabled")+'>',esc(d.ip+" / "+d.serial),esc(d.model),esc(disk.name+" "+(disk.model||"")),esc(disk.uid),gib(disk.size),reason])))+
 '<button id="save" class="primary">核对任务</button>',true);
 $("save").onclick=safe(async()=>{
    const picks=[...document.querySelectorAll('[name=diskPick]:checked')].map(e=>list[e.value]);
    if(!picks.length)throw Error("请选择磁盘");
    const image=x?x.image:$("diskName").value.trim(),text=picks.map(a=>a.d.ip+" / "+a.d.serial+" / "+a.disk.uid).join("\n");
    const token="RESTORE "+image;
    if(x?prompt("覆盖以下整盘全部数据\n"+text+"\n请输入 "+token)!==token:!confirm("抓取 "+text+" → "+image))return;
    $("save").disabled=true;
    try{
     await api("imaging",{op:x?"restoredisk":"savedisk",image,confirm:x?token:"",parallel:x?Number($("parallel").value):1,targets:picks.map(a=>({device:a.d.id,boot:a.d.boot,uid:a.disk.uid}))});
     $("modal").close();await refresh();gotoPage("jobs")
    }finally{if($("save"))$("save").disabled=false}
 });
}
