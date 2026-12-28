const assert=require("node:assert/strict"),fs=require("node:fs");
const nodes={}, $=id=>nodes[id]??={value:"",files:[],insertAdjacentHTML(){},querySelectorAll:()=>[],replaceChildren(){},scrollIntoView(){},addEventListener(){},close(){}};
const safe=f=>f,modal=()=>{},workspaces={builds:{load(){}}},esc=String,gotoPage=()=>{},confirm=()=>true;
const base="CONFIG_X86_64=y\n"+"# abc\n".repeat(12000);
let doc,change,sent,preview;
function openCode(host,text,fn){
 doc=text;change=fn;
 return {destroy(){},value:()=>doc};
}
async function api(k,b){
 if(k.endsWith("start"))sent=b;
 if(k.endsWith("preview"))preview=b;
 return {ready:true,history:[],configs:["test"],config:k.endsWith("defaults")?base+"CONFIG_NGBE=m\n":base,rows:[]};
}
const form=eval(fs.readFileSync("static/compile.js","utf8")+"\ncompileForm");
(async()=>{
 await form();
 $("kpreset").value="test";
 await $("kpreset").onchange();
 assert(doc.includes("NGBE"));
 $("cfgReset").onclick();
 assert.equal(doc,base);
 doc+="CONFIG_TXGBE=m\n";change();
 await $("cfgPreview").onclick();
 $("kname").value="test";
 await $("save").onclick();
 assert.equal(sent.config,doc);
 assert.equal(preview.config,doc);
 assert.equal(sent.baseline,base);
 console.log("PASS editor integration with mocked view and API");
})();
