const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
let source=fs.readFileSync(path.join(__dirname,'static/app.js'),'utf8');
let code=source.slice(source.indexOf('const clean ='),source.indexOf('function detail(d)'));
vm.runInNewContext(code+`
const inv={cpu:{text:'Model name: Example CPU\\nCPU(s): 8'},memory:{text:'Handle 0x0001, DMI type 17, 40 bytes\\nMemory Device\\n Size: 32 GB\\n Locator: A1\\n Serial Number: M001\\nHandle 0x0002, DMI type 17, 40 bytes\\nMemory Device\\n Size: No Module Installed\\n Locator: A2'},disks:{blockdevices:[{name:'loop0',type:'loop'},{name:'sr0',type:'rom'},{name:'sda',type:'disk',size:1000000000000,serial:'D001'}]},network:[{name:'eno1',speed:'10000',driver_firmware:{text:'driver: ixgbe\\nfirmware-version: 1.2'}}],raid:{storcli:{text:'{"Controllers":[{"Model":"9560"}]}'}}};
let groups=inventoryGroups({ip:'192.168.254.1',serial:'SN',seen:1,inventory:JSON.stringify(inv)});
let disk=groups.find(g=>g.name==='磁盘');assert.equal(disk.rows.length,1);assert.equal(disk.rows[0][0],'/dev/sda');assert.equal(disk.rows[0][4],'1.00 TB');
assert.equal(groups.find(g=>g.name==='内存').rows.length,1);assert.equal(groups.find(g=>g.name==='内存').rows[0][5],'M001');
assert.equal(groups.find(g=>g.name==='网卡').rows[0][6],'1.2');
assert.equal(groups.find(g=>g.name.startsWith('RAID')).rows[0][1],'9560');
assert.equal(csvCell('=1+1'),"\\"'=1+1\\"");assert.equal(csvCell('a"b'),'"a""b"');
`,{assert,obj:JSON.parse,date:x=>String(x)});
console.log('PASS: formatted inventory, disk filtering, memory slots, NIC firmware, RAID JSON, CSV escaping');
const hw=fs.readFileSync(path.join(__dirname,'static/hardware.js'),'utf8');
vm.runInNewContext(hw.slice(hw.indexOf('const rfState ='),hw.indexOf('function rfPanel'))+`
const groups={};
rfGroups({state:'ok',bios:{SMT:'Enabled'},bios_sd:{SMT:'Auto'},bios_settings:{SMT:'Disabled'},items:[]},{},(name,cols,rows)=>groups[name]=rows);
assert.equal(groups['Redfish BIOS'][0][1],'Enabled');
assert.equal(groups['Redfish BIOS SD'][0][1],'Auto');
assert.equal(groups['Redfish BIOS 设置区'][0][1],'Disabled');
`,{assert,arr:x=>x||[]});
console.log('PASS: separate Suma BIOS, SD and Settings');
vm.runInNewContext(hw.slice(hw.indexOf('function extraGroups'),hw.indexOf('function reportRows'))+`
const result=extraGroups({agent_version:'0.19.0',nic_vendor:[{pci:'0000:01:00.0',ports:'eth0',tool:'flint',status:'成功',fields:[['PSID','ABC']],text:'PSID: ABC'}]});
assert.equal(result.find(g=>g.name==='网卡厂商参数').rows[0][3],'ABC');
assert.equal(result.find(g=>g.name==='网卡工具').rows[0][1],'eth0');
`,{assert,arr:v=>v||[],raidInfo:()=>({ctrl:[],pd:[],vd:[],issues:[]}),rfGroups:()=>{},commandText:()=>'',dmi:()=>[],date:String,fields:()=>({})});
console.log('PASS vendor hardware groups');
vm.runInNewContext(hw.slice(hw.indexOf('const canon ='),hw.indexOf('function topology'))+`
const details={"Drive /c0/e32/s4 - Detailed Information":{
  "Drive /c0/e32/s4 Device attributes":{"SN":" SAX1 ","Firmware Revision":"F1","Link Speed":"12Gb/s"},
  "Drive /c0/e32/s4 State":{"Media Error Count":0,"Drive Temperature":"32C"}}};
const json=x=>({text:JSON.stringify({Controllers:[{"Command Status":{Controller:0,Status:"Success"},"Response Data":x}]})});
const data=raidInfo({raid:{storcli:json({"PD LIST":[{"EID:Slt":"32:4",Size:"1.8 TB",Model:"Test",Med:"HDD",Intf:"SAS"}]}),storcli_physical:json(details),
ssacli:{text:"Smart Array in Slot 1\\n physicaldrive 1I:1:2\\n Model: SSD1\\n Firmware Revision: V2\\n Size: 2 TB"}}});
assert.equal(data.pd.length,2);assert.equal(data.pd[0][5],"SAX1");assert.equal(data.pd[0][7],"F1");
assert.equal(data.pd[0][8],"1.8 TB");assert.equal(data.pd[0][15],0);assert.equal(data.pd[1][7],"V2");
`,{assert,arr:v=>v||[],commandText:x=>x.text});
console.log("PASS physical drive detail and SSA");
