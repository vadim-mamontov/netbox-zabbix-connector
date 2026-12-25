const fs = require('node:fs'), assert = require('node:assert/strict');
const yaml = fs.readFileSync('zabbix_templates/standard-lag-lacp-zabbix-7.0.yaml','utf8');
const preprocess = new Function('value',yaml.split('                - |')[1].split('\n          tags:')[0]);
const input = [];
for (const i of [1,2]) {
    input.push('1.3.6.1.2.1.31.1.1.1.1.'+i+' = STRING: Po'+i);
    input.push('1.3.6.1.2.1.2.2.1.3.'+i+' = INTEGER: 161');
    for (const [field,value] of [[4,'Hex-STRING: 02 00 00 00 01 00'],[7,'INTEGER: '+i],
        [8,'Hex-STRING: 02 00 00 02 '+(i===1?'A3 02':'A2 6A')],[10,'INTEGER: 7']]) {
        input.push('1.2.840.10006.300.43.1.1.1.1.'+field+'.'+i+' = '+value);
    }
}
const rows = JSON.parse(preprocess(input.join('\n'))).aggregators;
assert.equal(rows.length,2);
assert.equal(rows[0].actor_system,'02:00:00:00:01:00');
assert.equal(rows[0].partner_system,'02:00:00:02:a3:02');
assert.equal(rows[1].partner_system,'02:00:00:02:a2:6a');
assert.equal(rows[1].actor_key,2);
assert.equal(rows[0].partner_key,7);
console.log('LAG SNMP preprocessing passed');
