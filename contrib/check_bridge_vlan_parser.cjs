const fs=require('fs');const code=fs.readFileSync('contrib/mikrotik_bridge_vlan_collection.js','utf8');
const replies={
 '/interface/bridge':[{name:'bridge1','vlan-filtering':'true'}],
 '/interface/bridge/port':[{interface:'bond1',bridge:'bridge1',pvid:'1'},{interface:'ether3',bridge:'bridge1',pvid:'10'}],
 '/interface/bridge/vlan':[{'bridge':'bridge1','vlan-ids':'10,20-21','current-tagged':'bridge1,bond1','current-untagged':''},{'bridge':'bridge1','vlan-ids':'10','current-tagged':'','current-untagged':'ether3'}]
};
global.HTTPAUTH_BASIC=1;global.HttpRequest=class{setHttpAuth(){}getStatus(){return 200;}get(url){return JSON.stringify(replies[url.split('/rest')[1]]);}};
const data=JSON.parse(new Function('value',code)(JSON.stringify({url:'https://test.invalid/rest',user:'test',password:'test'})));
const bond=data.rows.find(r=>r.interface==='bond1'),access=data.rows.find(r=>r.interface==='ether3');
if(JSON.stringify(bond.tagged_vlans)!=='[10,20,21]'||access.untagged_vlan!==10||access.pvid!==10||!bond.membership_complete)throw Error('REST membership parser failed');
console.log('PASS RouterOS bridge VLAN parser: ranges, current tagged/untagged membership and PVID');
