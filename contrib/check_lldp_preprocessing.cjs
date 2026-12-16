const fs=require('fs');
const run=new Function('value',fs.readFileSync('contrib/lldp_preprocessing.js','utf8'));
const raw=`1.0.8802.1.1.2.1.3.7.1.2.99 = INTEGER: 5
1.0.8802.1.1.2.1.3.7.1.3.99 = STRING: "Gi1/0/1"
1.0.8802.1.1.2.1.3.7.1.4.99 = STRING: "GigabitEthernet1/0/1"
1.0.8802.1.1.2.1.4.1.1.4.123.99.1 = INTEGER: 4
1.0.8802.1.1.2.1.4.1.1.5.123.99.1 = Hex-STRING: 02 00 00 00 00 01
1.0.8802.1.1.2.1.4.1.1.6.123.99.1 = INTEGER: 5
1.0.8802.1.1.2.1.4.1.1.7.123.99.1 = STRING: "ether1"
1.0.8802.1.1.2.1.4.1.1.9.123.99.1 = STRING: "test-router"`;
const result=JSON.parse(run(raw));
if(result.row_count!==1||result.rows[0].local_port_id!=='Gi1/0/1'||result.rows[0].remote_port_id!=='ether1'||result.rows[0].remote_chassis_mac!=='02:00:00:00:00:01')throw Error('LLDP parser failed');
if(JSON.parse(run('')).row_count!==0)throw Error('Empty LLDP failed');
console.log('PASS LLDP preprocessing and local port identity independent of ifIndex');
