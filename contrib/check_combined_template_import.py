from uuid import uuid4
from pathlib import Path
import yaml
from netbox_zabbix_connector.models import ZabbixServer
from netbox_zabbix_connector.utils.zabbixconnection import ZabbixConnection
source=yaml.safe_load(Path('/tmp/source/zabbix_templates/combined-snmp-inventory-zabbix-7.0-v2.yaml').read_text())
for template in source['zabbix_export']['templates']:
 for item in template.get('items',[]):
  for step in item.get('preprocessing',[]):
   assert step['type']=='JAVASCRIPT', (template['template'],step['type'])
   assert isinstance(step.get('parameters'),list) and len(step['parameters'])==1
prefix='Connector import check '+uuid4().hex[:8]+' '
def rewrite(value):
 if isinstance(value,dict):
  return {k:uuid4().hex if k=='uuid' else rewrite(v) for k,v in value.items()}
 if isinstance(value,list):return [rewrite(v) for v in value]
 return value
source=rewrite(source)
group_names={g['name']:prefix+g['name'] for g in source['zabbix_export']['template_groups']}
for group in source['zabbix_export']['template_groups']:group['name']=group_names[group['name']]
names=[]
for template in source['zabbix_export']['templates']:
 template['template']=prefix+template['template'];template['name']=prefix+template['name'];names.append(template['template'])
 for group in template['groups']:group['name']=group_names[group['name']]
with ZabbixConnection(ZabbixServer.objects.first()) as api:
 try:
  result=getattr(api.configuration,'import')(format='yaml',source=yaml.safe_dump(source,sort_keys=False),rules={'template_groups':{'createMissing':True},'templates':{'createMissing':True,'updateExisting':False},'items':{'createMissing':True,'updateExisting':False}})
  imported=api.template.get(output=['templateid','host'],filter={'host':names})
  assert len(imported)==len(names),(len(imported),result)
  print('PASS Zabbix 7.0 API imported the full isolated template set; all preprocessing steps valid')
 finally:
  imported=api.template.get(output=['templateid'],filter={'host':names})
  if imported:api.template.delete(*(t['templateid'] for t in imported))
  groups=api.templategroup.get(output=['groupid'],filter={'name':list(group_names.values())})
  if groups:api.templategroup.delete(*(g['groupid'] for g in groups))
