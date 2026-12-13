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
