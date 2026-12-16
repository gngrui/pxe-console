let folder="", libraryTab="files", moving=false;
const fileURL=(op,path,to="")=>"files?"+new URLSearchParams({op,path,to});
const joinRepo=n=>[folder,n].filter(Boolean).join("/");
function targetList(){
 return state.devices.filter(online).map(d=>'<label><input type="checkbox" name="transferTarget" value="'+esc(d.id)+'" '+(selected.has(d.id)?"checked":"")+'> '+esc(d.ip+" · "+d.serial)+'</label>').join("")||"暂无在线设备";
}
function transferDialog(remote){
 const send=!!remote,name=send?"发送文件":"回收文件";
 modal('<h2>'+name+'</h2><p>'+esc(remote||"按设备序列号写入 results")+'</p><label>Client 完整文件路径 · 不覆盖已有文件</label><input id="fileTarget" style="width:100%" value="'+esc(send?"/root/"+remote.split("/").pop():"/root/result.log")+'"><div class="choices">'+targetList()+'</div><button id="saveStep">另存为编排脚本</button><button id="save" class="primary">'+name+'</button>');
 const step=()=>({mode:send?"get":"put",remote,local:$("fileTarget").value});
 $("saveStep").onclick=safe(async()=>{const data=await api("transfer",step());$("modal").close();script(data)});
 $("save").onclick=safe(async()=>{
   const devices=[...document.querySelectorAll('[name=transferTarget]:checked')].map(i=>i.value);
   if(!devices.length)throw Error("请选择在线设备");
   await api("dispatch",{devices,transfer:step()});$("modal").close();await refresh();gotoPage("jobs")
 });
}
async function library(){
 const box=$("library");
 const rows=await api(fileURL("list",folder));
 if(!box.isConnected)return;
 box.innerHTML='<div class="toolbar"><button id="scriptsTab">我的脚本</button><button id="upDir">↑ 上级</button><button id="mkdir">新建目录</button><button id="pick" class="primary">上传文件</button><input type="file" multiple hidden id="uploads"><button id="collectFile">回收文件</button><button id="scanFiles">刷新</button><span id="progress"></span></div><div class="toolbar">文件库 / '+esc(folder)+'</div>'+
 table(["名称","大小","修改时间","操作"],rows.map((f,i)=>tr([
 (f.folder?"▸ ":"")+esc(f.name),f.folder?"—":f.size.toLocaleString()+" B",new Date(f.mtime*1000).toLocaleString(),
 (f.folder?["打开"]:["下载","发送","转为脚本"]).concat(["移动","删除"]).map(a=>'<button data-file="'+i+'">'+a+'</button>').join(" ")])));
 $("scriptsTab").onclick=()=>{libraryTab="scripts";render()};
 $("scanFiles").onclick=safe(library);
 $("collectFile").onclick=()=>transferDialog("");
 $("upDir").onclick=()=>{folder=folder.split("/").slice(0,-1).join("/");safe(library)()};
 $("mkdir").onclick=safe(async()=>{const n=prompt("目录名");if(n){await api(fileURL("mkdir",joinRepo(n)),{});await library()}});
 $("pick").onclick=()=>$("uploads").click();
 async function upload(files){
  if(moving)return;
  moving=true;
  try{for(const f of files){
    await new Promise((resolve,reject)=>{
      const x=new XMLHttpRequest();x.open("POST","/api/"+fileURL("put",joinRepo(f.name)));x.setRequestHeader("X-PXE-Console","web");
      x.upload.onprogress=e=>{if($("progress"))$("progress").textContent=f.name+" "+Math.round(e.loaded*100/Math.max(f.size,1))+"%"};
      x.onload=()=>x.status===200?resolve():reject(Error(x.responseText));x.onerror=()=>reject(Error("上传中断"));x.send(f)
    })
  }}finally{moving=false;if($("library"))await library()}
 }
 $("uploads").onchange=safe(e=>upload(e.target.files));
 box.ondragover=e=>e.preventDefault();box.ondrop=safe(e=>{e.preventDefault();return upload(e.dataTransfer.files)});
 box.querySelectorAll("[data-file]").forEach(btn=>btn.onclick=safe(async()=>{
   const f=rows[btn.dataset.file],p=joinRepo(f.name);
   switch(btn.textContent){
    case "打开":folder=p;break;
    case "发送":return transferDialog(p);
    case "下载":case "转为脚本":{
     const convert=btn.textContent==="转为脚本";
     if(convert&&f.size>256*1024)throw Error("脚本超过 256 KiB");
     const r=await fetch("/api/"+fileURL("get",p),{headers:{"X-PXE-Console":"web"}});
     if(!r.ok)throw Error(await r.text());
     if(convert)return script({name:f.name,body:await r.text()});
     const a=document.createElement("a");a.href=URL.createObjectURL(await r.blob());a.download=f.name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);return
    }
    case "移动":{const dest=prompt("相对文件库根目录的新路径",p);if(dest&&dest!==p)await api(fileURL("move",p,dest),{});break}
    case "删除":if(confirm("删除 "+p+"？仅能删除空目录。"))await api(fileURL("delete",p),{});break
   }
   await library()
 }));
}
