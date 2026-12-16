"""Explicit RouterOS bridge VLAN memberships, without FDB/name inference."""
from django.contrib.contenttypes.models import ContentType
from django.utils.text import slugify
from ipam.models import VLAN,VLANGroup
from dcim.models import Interface,Site


def sync_bridge_vlans(device,snapshot,log):
    count=0
    for row in snapshot.get('rows',[]):
        name=row.get('interface');bridge=row.get('bridge_interface')
        if not name or not bridge:
            log.warning('VLAN membership row missing interface/bridge; skipped.')
            continue
        iface=Interface.objects.filter(device=device,name=name).first()
        if iface is None:
            log.warning('VLAN membership: interface %s is not imported on %s; skipped.',name,device)
            continue
        complete=row.get('membership_complete') is True
        definitions={int(v['vid']):v for v in row.get('vlans',[]) if isinstance(v,dict) and str(v.get('vid','')).isdigit()}
        def resolve(value):
            vid=int(value)
            if not 1<=vid<=4094:raise ValueError('VLAN ID out of range')
            matches=VLAN.objects.filter(vid=vid,site=device.site)
            if matches.count()==1:return matches.first()
            group_name=f'Zabbix {device.pk}/{bridge}'[:100]
            group,_=VLANGroup.objects.get_or_create(name=group_name,scope_type=ContentType.objects.get_for_model(Site),scope_id=device.site_id,defaults={'slug':slugify(group_name)[:100]})
            vlan,_=VLAN.objects.get_or_create(group=group,vid=vid,defaults={'site':device.site,'name':str(definitions.get(vid,{}).get('name') or f'VLAN {vid}')[:64],'status':'active'})
            return vlan
        tagged=[resolve(v) for v in row.get('tagged_vlans',[])]
        untagged=resolve(row['untagged_vlan']) if row.get('untagged_vlan') is not None else None
        if tagged or (not complete and iface.tagged_vlans.exists()):iface.mode='tagged'
        elif untagged:iface.mode='access'
        elif complete:iface.mode=''
        if complete or untagged:
            iface.untagged_vlan=untagged
        parent=Interface.objects.filter(device=device,name=bridge).first()
        if parent and parent.pk!=iface.pk:
            iface.bridge=parent
        iface.save()
        if complete:iface.tagged_vlans.set(tagged)
        elif tagged:iface.tagged_vlans.add(*tagged)
        log.info('Bridge VLAN membership: %s bridge=%s tagged=%s untagged=%s pvid=%s complete=%s',iface,bridge,[v.vid for v in tagged],untagged.vid if untagged else None,row.get('pvid'),complete)
        count+=1
    return count
