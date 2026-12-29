let folder="", libraryTab="files", moving=false;
const fileURL=(op,path,to="")=>"files?"+new URLSearchParams({op,path,to});
const joinRepo=n=>[folder,n].filter(Boolean).join("/");
function targetList(){
 return state.devices.filter(online).map(d=>'<label><input type="checkbox" name="transferTarget" value="'+esc(d.id)+'" '+(selected.has(d.id)?"checked":"")+'> '+esc(d.ip+" · "+d.serial)+'</label>').join("")||"暂无在线设备";
}
function transferDialog(remote,tree=false){
 const send=!!remote,name=tree?"发送文件夹":send?"发送文件":"回收文件";
 modal('<h2>'+name+'</h2><p>'+esc(remote||"按设备序列号写入 results")+'</p><label>Client '+(tree?"目标目录（含目录名） · 保留子目录，目标必须不存在":"完整文件路径 · 不覆盖已有文件")+'</label><input id="fileTarget" style="width:100%" value="'+esc(send?"/root/"+remote.split("/").pop():"/root/result.log")+'"><div class="choices">'+targetList()+'</div><button id="saveStep">另存为编排脚本</button><button id="save" class="primary">'+name+'</button>');
 const step=()=>({mode:tree?"tree":send?"get":"put",remote,local:$("fileTarget").value});
 $("saveStep").onclick=safe(async()=>{const data=await api("transfer",step());$("modal").close();script(data)});
 $("save").onclick=safe(async()=>{
   const devices=[...document.querySelectorAll('[name=transferTarget]:checked')].map(i=>i.value);
   if(!devices.length)throw Error("请选择在线设备");
   await api("dispatch",{devices,transfer:step()});$("modal").close();await refresh();gotoPage("jobs")
 });
}
const branches=new Set(JSON.parse(sessionStorage.getItem("fleet.folders")||'[""]'));
const directoryCache=new Map();
let listing=0;
folder=sessionStorage.getItem("fleet.current")||"";
function parents(path){
 const parts=path?path.split("/"):[];
 return parts.map((_,i)=>parts.slice(0,i).join("/"));
}
async function navigateDir(path){
 if(moving)return;
 folder=path;
 for(const dir of [...parents(path),path])branches.add(dir);
 await library();
}
function drawFolders(){
 const tree=$("repoTree");
 if(!tree)return;
 const top=tree.scrollTop;
 sessionStorage.setItem("fleet.folders",JSON.stringify([...branches]));
 sessionStorage.setItem("fleet.current",folder);
 function row(path,depth){
   const children=directoryCache.get(path),open=branches.has(path);
   const name=path.split("/").pop()||"文件库";
   const line=document.createElement("div");
   line.className="dirLine";
   line.style.paddingLeft=depth*15+"px";
   line.classList.toggle("current",folder===path);
   const arrow=document.createElement("button");
   arrow.textContent=open?"▾":"▸";
   arrow.setAttribute("aria-expanded",String(open));
   arrow.title=open?"折叠":"展开";
   arrow.disabled=children?.length===0;
   arrow.onclick=safe(async()=>{
     if(open)branches.delete(path);
     else{
       if(!children)directoryCache.set(path,(await api(fileURL("list",path))).filter(f=>f.folder));
       branches.add(path)
     }
     drawFolders()
   });
   const link=document.createElement("button");
   link.textContent=name;
   link.dataset.dir=path;
   link.title=path||"文件库";
   if(folder===path)link.setAttribute("aria-current","location");
   link.onclick=safe(()=>navigateDir(path));
   line.append(arrow,link);
   tree.append(line);
   if(open&&children)for(const child of children)row([path,child.name].filter(Boolean).join("/"),depth+1)
 }
 tree.replaceChildren();row("",0);tree.scrollTop=top;
}
async function library(){
 const box=$("library");
 const id=++listing,path=folder,top=$("repoTree")?.scrollTop||0;
 const paths=new Set(["",...parents(path),...branches,path]);
 let rows;
 for(const dir of paths){
   if(dir!==path&&directoryCache.has(dir))continue;
   let entries;
   try{entries=await api(fileURL("list",dir))}
   catch(err){
     if(id!==listing)return;
     if(!dir)throw err;
     branches.delete(dir);directoryCache.delete(dir);
     if(path===dir||path.startsWith(dir+"/"))return navigateDir("");
     continue
   }
   if(id!==listing||!box.isConnected)return;
   directoryCache.set(dir,entries.filter(f=>f.folder));
   if(dir===path)rows=entries;
 }
 for(const dir of parents(path))branches.add(dir);
 box.innerHTML='<div class="toolbar"><button id="scriptsTab">我的脚本</button><button id="upDir">↑ 上级</button><button id="mkdir">新建目录</button><button id="pick" class="primary">上传文件</button><input type="file" multiple hidden id="uploads"><button id="collectFile">回收文件</button><button id="scanFiles">刷新</button><input id="fileSearch" placeholder="筛选当前目录"><span id="progress"></span></div><div class="repoSplit"><div id="repoTree" aria-label="目录树"></div><div class="repoFiles"><div class="toolbar">文件库 / '+esc(folder)+'</div>'+
 table(["名称","大小","修改时间","操作"],rows.map((f,i)=>tr([
 (f.folder?"▸ ":"")+esc(f.name),f.folder?"—":f.size.toLocaleString()+" B",new Date(f.mtime*1000).toLocaleString(),
 (f.folder?["打开","发送文件夹"]:["下载","发送",...(/\.(zip|tar|tar\.(gz|xz|bz2)|tgz)$/i.test(f.name)?["解压"]:[]),...(folder.startsWith("tools/BIOS")&&/^(SCELNX|AMISCE)/i.test(f.name)?["采集 BIOS"]:[]),"预览","转为脚本"]).concat(["压缩","移动","删除"]).map(a=>'<button data-file="'+i+'">'+a+'</button>').join(" ")])));
 drawFolders();
 $("repoTree").scrollTop=top;
 $("repoTree").querySelector(".current")?.scrollIntoView({block:"nearest"});
 box.querySelectorAll("tbody tr").forEach((r,i)=>{
   if(rows[i].folder){
     const link=document.createElement("button");
     link.className="dirOpen";link.textContent=rows[i].name;
     link.onclick=safe(()=>navigateDir(joinRepo(rows[i].name)));
     r.cells[0].replaceChildren(link)
   }
 });
 $("fileSearch").oninput=e=>box.querySelectorAll("tbody tr").forEach(r=>r.hidden=!r.cells[0].textContent.toLowerCase().includes(e.target.value.toLowerCase()));
 $("scriptsTab").onclick=()=>{libraryTab="scripts";render()};
 $("scanFiles").onclick=safe(()=>{directoryCache.clear();return library()});
 $("collectFile").onclick=()=>transferDialog("");
 $("upDir").onclick=safe(()=>navigateDir(folder.split("/").slice(0,-1).join("/")));
 $("mkdir").onclick=safe(async()=>{const n=prompt("目录名");if(n){await api(fileURL("mkdir",joinRepo(n)),{});await library()}});
 $("pick").onclick=()=>$("uploads").click();
 async function upload(files){
  if(moving)return;
  moving=true;
  const destination=folder;
  try{for(const f of files){
    const path=[destination,f.name].filter(Boolean).join("/"),key=JSON.stringify(["upload",path,f.size,f.lastModified]);
    let id=localStorage.getItem(key);
    if(!id||!confirm("继续上次上传？请确认是同一个文件。")){
      id=Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,"0")).join("");
      localStorage.setItem(key,id)
    }
    const suffix="&id="+id+"&total="+f.size;
    let {offset}=await api(fileURL("offset",path)+suffix);
    const start=performance.now(),base=offset;
    do{
      const r=await fetch("/api/"+fileURL("chunk",path)+suffix+"&offset="+offset,{method:"POST",headers:{"X-PXE-Console":"web"},body:f.slice(offset,offset+8388608)});
      const reply=await r.json();
      if(!r.ok)throw Error(reply.error);
      offset=reply.offset;
      const rate=(offset-base)*1000/(performance.now()-start);
      if($("progress"))$("progress").textContent=f.name+" · "+Math.round(100*offset/Math.max(1,f.size))+"% · "+(rate/1048576).toFixed(1)+" MiB/s · 剩余 "+Math.ceil((f.size-offset)/Math.max(1,rate))+" 秒";
    }while(offset<f.size);
    localStorage.removeItem(key)
  }}finally{moving=false;if($("library"))await library()}
 }
 $("uploads").onchange=safe(e=>upload(e.target.files));
 box.ondragover=e=>e.preventDefault();box.ondrop=safe(e=>{e.preventDefault();return upload(e.dataTransfer.files)});
 box.querySelectorAll("[data-file]").forEach(btn=>btn.onclick=safe(async()=>{
   const f=rows[btn.dataset.file],p=joinRepo(f.name);
   switch(btn.textContent){
    case "发送文件夹":return transferDialog(p,true);
    case "压缩":case "解压":{
     const pack=btn.textContent==="压缩";
     const base=f.name.replace(/\.(zip|tar\.(gz|xz|bz2)|tgz|tar)$/i,"");
     const n=prompt(pack?"压缩包名称（.zip 或 .tar.gz）":"解压到当前目录下的新文件夹",pack?f.name+".zip":base+(rows.some(x=>x.name===base)?"_解压":""));
     if(!n)return;
     if(n.includes("/")||n.includes("\\")||n.startsWith("."))throw Error("请输入当前目录下的有效名称");
     const status=$("progress");
     status.textContent=pack?"正在压缩…":"正在解压…";
     btn.disabled=true;
     try{await api(fileURL(pack?"pack":"unpack",p,joinRepo(n)),{})}
     finally{btn.disabled=false;status.textContent=""}
     break
    }
    case "打开":return navigateDir(p);
    case "采集 BIOS":{
      const biosTargets = state.devices
        .filter((d) => online(d) && (typeof detectDeviceProfile !== "function" || detectDeviceProfile(obj(d.inventory))))
        .map((d) => {
          const p = typeof detectDeviceProfile === "function" ? detectDeviceProfile(obj(d.inventory)) : null;
          return `<label><input type="checkbox" name="transferTarget" value="${esc(d.id)}" ${selected.has(d.id) ? "checked" : ""}> ${esc(
            d.ip + " · " + d.serial + (p ? " (" + p.name + ")" : "")
          )}</label>`;
        })
        .join("") || "暂无在线的中科可控 R6240H0 或曙光 H620-G30 设备";
      modal('<h2>带内 BIOS 采集（仅限已适配机型）</h2><p>'+esc(p)+'</p><p>以 root 临时执行 SCELNX /o /s 导出。当前后端仅支持 <b>中科可控 R6240H0</b> 与 <b>曙光 H620-G30</b>，每次仅选一台。</p><div class="choices">'+biosTargets+'</div><button id="save" class="primary">执行一次</button>');
      $("save").onclick=safe(async()=>{
        const devices=[...document.querySelectorAll('[name=transferTarget]:checked')].map(e=>e.value);
        await api("dispatch",{devices,biosFile:p});$("modal").close();await refresh();gotoPage("jobs")
      });return;}
    case "发送":return transferDialog(p);
    case "下载":case "预览":case "转为脚本":{
     const convert=btn.textContent==="转为脚本";
     if(btn.textContent!=="下载"&&f.size>256*1024)throw Error("脚本超过 256 KiB");
     const r=await fetch("/api/"+fileURL("get",p),{headers:{"X-PXE-Console":"web"}});
     if(!r.ok)throw Error(await r.text());
     if(btn.textContent==="预览")return modal("<h2>"+esc(f.name)+"</h2><pre>"+esc(await r.text())+"</pre>",true);
     if(convert)return script({name:f.name,body:await r.text()});
     const a=document.createElement("a");a.href=URL.createObjectURL(await r.blob());a.download=f.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);return
    }
    case "移动":{
     const dest=prompt("输入已有目录或新路径（相对文件库根目录，同名嵌套自动合并） · .. 上级 · / 根目录",p);
     if(dest&&dest!==p)await api(fileURL("move",p,dest),{});break}
    case "删除":if(confirm("删除 "+p+"？仅能删除空目录。"))await api(fileURL("delete",p),{});break
   }
   directoryCache.clear();await library()
 }));
}
