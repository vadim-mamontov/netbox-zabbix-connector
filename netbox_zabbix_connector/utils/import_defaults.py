"""Conservative suggestions for the editable bulk import form."""
import re
from .site_matching import match_site
from netbox_zabbix_connector.utils.bulk_matching import normalize
from netbox_zabbix_connector.utils.inventory_sync import infer_vendor


def vendor_key(value):
    value=normalize(value)
    if value.startswith('cisco'):
        return 'cisco'
    if value.startswith('mikrotik') or value in ('routerboard', 'routeros'):
        return 'mikrotik'
    return value


def model_key(value):
    value=str(value or '').strip()
    value=re.sub(r'(?i)^(?:cisco(?: systems(?:,? inc\.?)?)?|mikrotik)\s+', '', value)
    value=re.sub(r'(?i)^routerboard\s+(?!rb|ccr|crs|css)', 'RB', value)
    value=re.sub(r'(?i)^routerboard\s+', '', value)
    return re.sub(r'[^a-z0-9+]', '', value.lower())


def match_device_type(host, types):
    inventory=host.get('inventory') or {}
    models=[inventory.get(k,'') for k in ('model','hardware','hardware_full')]+host.get('_model_values',[])+[host.get('_model','')]
    evidence=' '.join(t.get('name',t.get('host','')) for t in host.get('parentTemplates',[]))+' '+host.get('_system_description','')
    vendor=next((v for v in [inventory.get('vendor'),host.get('_vendor')] if v and not str(v).isdigit() and vendor_key(v) not in ('unknown','unknown-manufacturer','n-a')), '')
    if not vendor or vendor_key(vendor) in ('unknown','1','n-a'):
        vendor=infer_vendor({**inventory,'model':next((m for m in models if m), '')},evidence)
    wanted={model_key(m) for m in models if m}
    texts=[str(m) for m in models if m]+[host.get('_system_description','')]
    ranked=[]
    for candidate in types:
        if vendor and vendor_key(candidate.manufacturer.name)!=vendor_key(vendor):
            continue
        candidate_key=model_key(candidate.model)
        exact=candidate_key and candidate_key in wanted
        # Match a complete product token within sysDescr/hardware text, never a short model prefix.
        pattern=r'(?<![a-zA-Z0-9+_-])'+re.escape(candidate.model)+r'(?![a-zA-Z0-9+_-])'
        embedded=any(re.search(pattern,text,re.I) for text in texts) if candidate.model else False
        score=100 if exact else 70 if embedded else 0
        if score:
            ranked.append((score,candidate))
    if not ranked:
        return None, 'No existing device type matched Zabbix model values: '+(', '.join(str(m) for m in models if m) or '(none reported)')+'; manufacturer: '+(str(vendor) or '(unknown)')
    best=max(score for score,_ in ranked)
    winners=[candidate for score,candidate in ranked if score==best]
    if len(winners)!=1:
        return None, 'Ambiguous device type match; review model/manufacturer: '+', '.join(str(c) for c in winners[:5])
    return winners[0], 'device type matched Zabbix model/vendor: '+str(winners[0])


def suggest_defaults(host, form, settings, sites=None):
    inventory=dict(host.get('inventory') or {})
    if not inventory.get('model') and host.get('_model'):
        inventory['model']=host['_model']
    tags={normalize(t['tag']): t.get('value','') for t in host.get('tags',[])}
    evidence=' '.join(t.get('name',t.get('host','')) for t in host.get('parentTemplates',[]))+' '+' '.join(g.get('name','') for g in host.get('hostgroups',[]))
    vendor=infer_vendor(inventory,evidence)
    reasons=[]; result={}
    if sites is None:
        sites = form.fields['site'].queryset.values_list('pk', 'slug')
    site_id = match_site(host, sites)
    if site_id is not None:
        result['site'] = site_id
        reasons.append('site matched Zabbix hostname')
    models=[inventory.get(k,'') for k in ('model','hardware','hardware_full')]+host.get('_model_values',[])+[host.get('_model','')]
    matched, explanation=match_device_type(host, form.fields['device_type'].queryset.select_related('manufacturer'))
    reasons.append(explanation)
    if matched:
        result['device_type']=matched.pk
    roles=list(form.fields['role'].queryset)
    explicit=tags.get('netbox-role') or tags.get('device-role') or tags.get('role') or inventory.get('type','')
    matches=[r for r in roles if normalize(explicit) in (normalize(r.name),normalize(r.slug))] if explicit else []
    if not matches:
        text=(' '+evidence+' '+inventory.get('type','')+' '+' '.join(str(m) for m in models)).lower()
        families=[]
        for family, pattern in [('firewall',r'\b(?:fortigate|firewall|fortios)\b'),('switch',r'\b(?:switch|switches|catalyst)\b|\b(?:crs|css)\d'),('router',r'\b(?:router|routers)\b|\b(?:ccr|rb|isr|asr)\d'),('access-point',r'\b(?:access point|wireless ap)\b')]:
            if re.search(pattern,text):families.append(family)
        if len(families)==1:
            family=families[0]
            aliases={'firewall':{'firewall','firewalls'},'switch':{'switch','switches'},'router':{'router','routers'},'access-point':{'access-point','ap','wireless-ap'}}[family]
            matches=[r for r in roles if normalize(r.name) in aliases or normalize(r.slug) in aliases]
    if len(matches)==1:
        result['role']=matches[0].pk;reasons.append('role matched Zabbix tags/inventory/templates/groups')
    for name, setting in [('site','default_site_id'),('device_type','default_device_type_id'),('role','default_role_id')]:
        if name not in result:
            value=getattr(settings,setting)
            if value and form.fields[name].queryset.filter(pk=value).exists():
                result[name]=value;reasons.append('configured default '+name.replace('_',' '))
    return result, reasons
