var values={}, records=String(value).split(/\r?\n/);
for(var i=0;i<records.length;i++){
    var m=/^\s*\.?(\d+(?:\.\d+)+)\s*=\s*(.*)$/.exec(records[i]);
    if(!m||/No Such|No more variables|End of MIB/i.test(m[2]))continue;
    values[m[1]]=m[2];
}
function raw(s){return s===undefined?null:String(s).replace(/^(?:STRING|Hex-STRING|INTEGER|OID|OCTET STRING):\s*/i,'').replace(/^"|"$/g,'').trim();}
function text(s){
    var t=raw(s);if(t===null)return null;
    if(/^Hex-STRING:/i.test(s)){
        var a=t.split(/[:\s]+/),out='';
        for(var j=0;j<a.length;j++){if(!/^[0-9a-f]{2}$/i.test(a[j]))return null;var n=parseInt(a[j],16);if(n<32||n>126)return null;out+=String.fromCharCode(n);}
        return out||null;
    }
    return t||null;
}
function num(s){var t=raw(s),m=t&&(/\((-?\d+)\)$/.exec(t)||/^(-?\d+)$/.exec(t));return m?Number(m[1]):null;}
function mac(s){var t=raw(s);if(!t)return null;var a=t.split(/[:\s-]+/);if(a.length!==6)return null;for(var j=0;j<6;j++){if(!/^[0-9a-f]{1,2}$/i.test(a[j]))return null;a[j]=('0'+a[j].toLowerCase()).slice(-2);}return a.join(':');}
var local='1.0.8802.1.1.2.1.3.7.1.',remote='1.0.8802.1.1.2.1.4.1.1.',indexes={};
for(var oid in values){
    var prefix=remote+'7.';
    if(oid.indexOf(prefix)===0)indexes[oid.slice(prefix.length)]=true;
}
var rows=[];
Object.keys(indexes).sort().forEach(function(k){
    var parts=k.split('.');if(parts.length!==3)return;
    var port=parts[1],ls=num(values[local+'2.'+port]),rs=num(values[remote+'6.'+k]),cs=num(values[remote+'4.'+k]);
    rows.push({local_port_number:Number(port),local_port_id_subtype:ls,local_port_id:text(values[local+'3.'+port]),
        local_port_mac:ls===3?mac(values[local+'3.'+port]):null,local_port_description:text(values[local+'4.'+port]),
        remote_system_name:text(values[remote+'9.'+k]),remote_port_id_subtype:rs,remote_port_id:rs===3?null:text(values[remote+'7.'+k]),
        remote_port_mac:rs===3?mac(values[remote+'7.'+k]):null,remote_port_description:text(values[remote+'8.'+k]),
        remote_chassis_mac:cs===4?mac(values[remote+'5.'+k]):null});
});
var result=JSON.stringify({schema_version:1,table:'lldp_neighbors',coverage:rows.length?'observed_rows':'no_neighbors_not_proof_of_absence',row_count:rows.length,rows:rows});
if(result.length>20000)throw 'LLDP snapshot exceeds safe text limit; split collection. No partial snapshot stored.';
return result;