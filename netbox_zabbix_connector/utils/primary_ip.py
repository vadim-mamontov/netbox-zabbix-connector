"""Set NetBox's primary IP from an explicitly configured Zabbix polling IP."""
import ipaddress
from django.db import transaction
from django.contrib.contenttypes.models import ContentType
from dcim.models import Device,Interface
from ipam.models import IPAddress
from netbox_zabbix_connector.models import ZabbixDeviceLink
from netbox_zabbix_connector.utils.inventory_audit import log_inventory_changes
from netbox_zabbix_connector.utils.inventory_reconcile import Reconciler


def polling_primary(link, interfaces, log):
    endpoints=[]
    priority={'2':0,'1':1,'3':2,'4':3}
    for row in interfaces:
        if str(row.get('main','1'))!='1' or str(row.get('useip','1'))!='1':
            continue
        try:
            address=ipaddress.ip_address(str(row.get('ip','')).strip())
            if not address.is_unspecified:
                endpoints.append((priority.get(str(row.get('type')),9),str(address),address))
        except ValueError:
            continue
    if not endpoints:
        log.info('No literal main polling IP reported by Zabbix; primary address preserved (DNS targets are not guessed).')
        return 0
    address=sorted(endpoints,key=lambda e:(e[0],e[1]))[0][2]
    with transaction.atomic():
        device=Device.objects.select_for_update().get(pk=link.device_id)
        ct=ContentType.objects.get_for_model(Interface)
        candidates=IPAddress.objects.filter(address__net_host=str(address))
        owned=list(candidates.filter(assigned_object_type=ct,assigned_object_id__in=device.interfaces.values('pk')))
        if len(owned)>1:
            log.warning('Polling IP %s exists in multiple routing domains on %s; primary address preserved.',address,device)
            return 0
        obj=owned[0] if owned else candidates.filter(vrf__isnull=True).first()
        if obj and obj.assigned_object_id and getattr(obj.assigned_object,'device_id',None)!=device.pk:
            log.warning('Skipping primary polling IP %s: assigned to %s; it will not be reassigned.',address,obj.assigned_object)
            return 0
        before={}
        def capture(target,state):
            state[(target._meta.label_lower,target.pk)]=(str(target)[:200],target.serialize_object(exclude=['created','last_updated']))
        capture(device,before)
        if obj:
            capture(obj,before)
        tracked=ZabbixDeviceLink.objects.select_for_update().get(pk=link.pk)
        reconcile=Reconciler(tracked,log=log,source='zabbix.polling')
        if not obj or not obj.assigned_object_id:
            iface=device.interfaces.filter(name='Zabbix management').first()
            if iface:
                capture(iface,before)
            else:
                iface=Interface.objects.create(device=device,name='Zabbix management',type='virtual',enabled=True,mgmt_only=True)
            if obj is None:
                obj=IPAddress(address=f'{address}/{32 if address.version==4 else 128}',status='active')
            obj.assigned_object=iface
            obj.save()
            reconcile.remember(iface,'polling-interface')
        else:
            iface=obj.assigned_object
            if iface and iface.name=='Zabbix management':
                capture(iface,before)
        field='primary_ip4' if address.version==4 else 'primary_ip6'
        changed=getattr(device,field+'_id')!=obj.pk
        setattr(device,field,obj)
        device.save()
        reconcile.remember(obj,f'ip:{obj.address}')
        reconcile.finish(tracked,allow_delete=False)
        after={};capture(device,after);capture(obj,after)
        if iface and iface.name=='Zabbix management':
            capture(iface,after)
        log_inventory_changes(device,before,after,tracked,'zabbix.polling')
        log.info('Polling primary IP for %s: %s on %s (%s).',device,obj.address,iface,'updated' if changed else 'already current')
        return int(changed)

