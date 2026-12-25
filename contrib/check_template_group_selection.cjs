const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('netbox_zabbix_connector/templates/netbox_zabbix_connector/template_group_script.html','utf8').split('<script>')[1].split('</script>')[0];
for (const tom of [false,true]) {
  function select(items) {
    return {items, get selectedOptions(){return this.items.map(value=>({value}))},
      get options(){return ['1','2','3','4','5'].map(value=>{const self=this;return {value,set selected(on){self.items=self.items.filter(i=>i!==value);if(on)self.items.push(value)}}})},
      get tomselect(){return tom?this:null},setValue(ids){this.items=Array.from(ids)},enable(){},disable(){},
      addEventListener(k,fn){this[k]=fn}};
  }
  const groups=select([]), target=select(['1']), toggle=select([]);
  toggle.dataset={current:'10'};
  const ids={'zbx-template-members':{textContent:'{"a":["1","2","3"],"b":["3","4"]}'},'link-template-groups':groups,'edit-templates':target,'update-templates':toggle,'hostid':Object.assign(select([]),{value:'10'}),'template-replace-note':{}};
  vm.runInNewContext(source,{document:{getElementById:id=>ids[id],querySelectorAll:()=>[],addEventListener(){}}});
  assert.equal(groups.disabled,true);
  toggle.checked=true;toggle.change();
  assert.equal(target.disabled,false);
  groups.items=['a'];groups.change();
  assert.deepEqual(target.items,['1','2','3']);
  target.items=['1','2','5'];
  groups.items=['a','b'];groups.change();
  assert.deepEqual(target.items.sort(),['1','2','4','5']);
  groups.items=[];groups.change();
  assert.deepEqual(target.items.sort(),['1','5']);
}
console.log('Native and Tom Select group selection checks passed');
for (const tom of [true,false]) {
  function multi(options, selected=[]) {
    const control={options:options.map(value=>({value,selected:selected.includes(value)})),
      get selectedOptions(){return this.options.filter(o=>o.selected)},
      get items(){return this.selectedOptions.map(o=>o.value)},
      setValue(items){this.options.forEach(o=>o.selected=items.includes(o.value))},
      addEventListener(k,f){this[k]=f}};
    if(tom)control.tomselect=control;
    return control;
  }
  const groups=multi(['g']), templates=multi(['1','2','3','4']);
  const ids={'zbx-template-members':{textContent:'{"g":["1","2"]}'},'bulk-template-groups':groups,'bulk-templates':templates,'copy-templates':multi([]),'copy-result':{dataset:{label:'Updated',empty:'Empty'}}};
  ids['copy-hostgroups']=multi([]);
  ids['bulk-hostgroups']=multi(['6','7']);
  ids['hostgroups-result']={dataset:{label:'Copied',empty:'Empty'}};
  const rows=['create','link','link','create'].map((value,i)=>{
    const fields={hostgroups:multi(['5','6','7'],['5']),link_hostgroups:multi(['6','7']),mode:Object.assign(multi([]),{value}),template_groups:multi(['g']),templates:multi(['1','2','3','4'],['4']),link_templates:multi(['1','2','3','4']),update_templates:{checked:false,dispatchEvent(){}}};
    return {dataset:{row:i},fields,querySelector:q=>q==='.row-check'?{checked:i!==2,disabled:i===3}:fields[q.split('-').at(-1).split('"')[0]]};
  });
  vm.runInNewContext(source,{Event,document:{getElementById:id=>ids[id],querySelectorAll:()=>rows}});
  ids['copy-hostgroups'].click();
  assert.equal(ids['hostgroups-result'].textContent,'Empty');
  ids['bulk-hostgroups'].setValue(['6','7']);
  ids['copy-hostgroups'].click();
  assert.equal(ids['hostgroups-result'].textContent,'Copied 2');
  assert.deepEqual(rows[0].fields.hostgroups.items,['6','7']);
  assert.deepEqual(rows[1].fields.link_hostgroups.items,['6','7']);
  assert.deepEqual(rows[2].fields.link_hostgroups.items,[]);
  assert.deepEqual(rows[3].fields.hostgroups.items,['5']);
  assert.deepEqual(rows[0].fields.templates.items,['4']);
  ids['copy-templates'].click();
  assert.equal(ids['copy-result'].textContent,'Empty');
  groups.setValue(['g']);groups.change();
  assert.deepEqual(templates.items,['1','2']);
  templates.setValue(['2','3']);
  ids['copy-templates'].click();
  assert.equal(ids['copy-result'].textContent,'Updated 2');
  assert.deepEqual(rows[0].fields.templates.items,['2','3']);
  assert.deepEqual(rows[1].fields.link_templates.items,['2','3']);
  assert.equal(rows[1].fields.update_templates.checked,true);
  assert.deepEqual(rows[2].fields.link_templates.items,[]);
  assert.deepEqual(rows[3].fields.templates.items,['4']);
  rows[0].fields.template_groups.setValue([]);rows[0].fields.template_groups.change();
  assert.deepEqual(rows[0].fields.templates.items,['3']);
  assert.deepEqual(rows[1].fields.link_templates.items,['2','3']);
}
console.log('Bulk copy selection and isolation checks passed');
