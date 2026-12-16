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
 box.innerHTML='<div class="toolbar"><button id="scriptsTab">我的脚本</button><button id="upDir">↑ 上级</button><button id="mkdir">新建目录</button><button id="pick" class="primary">上传文件</button><input type="file" multiple hidden id="uploads"><button id="collectFile">回收文件</button><button id="scanFiles">刷新</button><input id="fileSearch" placeholder="筛选当前目录"><span id="progress"></span></div><div class="toolbar">文件库 / '+esc(folder)+'</div>'+
 table(["名称","大小","修改时间","操作"],rows.map((f,i)=>tr([
 (f.folder?"▸ ":"")+esc(f.name),f.folder?"—":f.size.toLocaleString()+" B",new Date(f.mtime*1000).toLocaleString(),
 (f.folder?["打开"]:["下载","发送","预览","转为脚本"]).concat(["移动","删除"]).map(a=>'<button data-file="'+i+'">'+a+'</button>').join(" ")])));
 $("fileSearch").oninput=e=>box.querySelectorAll("tbody tr").forEach(r=>r.hidden=!r.cells[0].textContent.toLowerCase().includes(e.target.value.toLowerCase()));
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
    const path=joinRepo(f.name),key=JSON.stringify(["upload",path,f.size,f.lastModified]);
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
    case "打开":folder=p;break;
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
    case "移动":{const dest=prompt("相对文件库根目录的新路径",p);if(dest&&dest!==p)await api(fileURL("move",p,dest),{});break}
    case "删除":if(confirm("删除 "+p+"？仅能删除空目录。"))await api(fileURL("delete",p),{});break
   }
   await library()
 }));
}
