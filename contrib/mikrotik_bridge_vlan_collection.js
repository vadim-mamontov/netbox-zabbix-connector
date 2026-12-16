var p=JSON.parse(value);
if(!p.url||!p.user||!p.password)throw 'Set ROS.INVENTORY.URL, USER and PASSWORD host macros for read-only RouterOS REST collection.';
if(!/^https:\/\//i.test(p.url))throw 'RouterOS inventory URL must use HTTPS.';
var base=p.url.replace(/\/+$/,''),request=new HttpRequest();
request.setHttpAuth(HTTPAUTH_BASIC,p.user,p.password);
function get(path){var body=request.get(base+path);if(request.getStatus()!==200)throw 'RouterOS REST '+path+' returned HTTP '+request.getStatus();var rows=JSON.parse(body);if(!Array.isArray(rows))throw 'RouterOS REST '+path+' did not return a table';return rows;}
var bridges=get('/interface/bridge'),ports=get('/interface/bridge/port'),vlans=get('/interface/bridge/vlan');
function yes(v){return v===true||v==='true'||v==='yes';}
function list(v){return Array.isArray(v)?v.map(String):String(v||'').split(',').map(function(x){return x.trim();}).filter(function(x){return !!x;});}
function ids(v){var out=[];list(v).forEach(function(x){var a=x.split('-'),lo=Number(a[0]),hi=a.length===1?lo:Number(a[1]);if(a.length>2||lo<1||hi>4094||lo>hi||lo%1||hi%1)throw 'Invalid RouterOS VLAN range';for(var n=lo;n<=hi;n++)if(out.indexOf(n)<0)out.push(n);});return out;}
var active={},byPort={},warnings=[];
bridges.forEach(function(b){if(yes(b['vlan-filtering'])&&!yes(b.disabled))active[b.name]=true;});
function port(bridge,name){var key=bridge+'|'+name;if(!byPort[key])byPort[key]={interface:name,bridge_interface:bridge,pvid:null,tagged_vlans:[],untagged_vlan:null,untagged_candidates:[],vlans:[],membership_complete:true};return byPort[key];}
ports.forEach(function(r){if(!active[r.bridge]||yes(r.disabled))return;var row=port(r.bridge,r.interface);var v=Number(r.pvid);row.pvid=v>=1&&v<=4094?v:null;});
vlans.forEach(function(r){
    if(!active[r.bridge]||yes(r.disabled))return;
    var vids=ids(r['vlan-ids']);
    var current=r['current-tagged']!==undefined&&r['current-untagged']!==undefined;
    var tagged=list(current?r['current-tagged']:r.tagged),untagged=list(current?r['current-untagged']:r.untagged);
    tagged.concat(untagged).forEach(function(name){var row=port(r.bridge,name);if(!current)row.membership_complete=false;vids.forEach(function(vid){if(!row.vlans.some(function(v){return v.vid===vid;}))row.vlans.push({vid:vid,name:'VLAN '+vid});});});
    tagged.forEach(function(name){var row=port(r.bridge,name);vids.forEach(function(vid){if(row.tagged_vlans.indexOf(vid)<0)row.tagged_vlans.push(vid);});});
    untagged.forEach(function(name){var row=port(r.bridge,name);vids.forEach(function(vid){if(row.untagged_candidates.indexOf(vid)<0)row.untagged_candidates.push(vid);});});
});
var rows=Object.keys(byPort).sort().map(function(key){var row=byPort[key];row.tagged_vlans.sort(function(a,b){return a-b;});if(row.untagged_candidates.length===1)row.untagged_vlan=row.untagged_candidates[0];else if(row.untagged_candidates.length>1){row.membership_complete=false;warnings.push('multiple_untagged:'+key);}delete row.untagged_candidates;return row;});
var json=JSON.stringify({schema_version:1,table:'bridge_vlan_membership',source:'RouterOS REST bridge VLAN filtering',coverage:rows.length?'observed_rows':'no_enabled_bridge_vlan_filtering_or_ports',row_count:rows.length,rows:rows,warnings:warnings});
if(json.length>20000)throw 'Bridge VLAN snapshot too large; split collection. No partial snapshot stored.';
return json;
