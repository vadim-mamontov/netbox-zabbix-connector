"""Write committed inventory changes to the native device Change Log."""
from uuid import uuid4
from django.contrib.contenttypes.models import ContentType
from core.models import ObjectChange
from dcim.models import Device,Interface,Module,ModuleBay,InventoryItem,ConsolePort,PowerPort,PowerOutlet,Cable,MACAddress
from ipam.models import IPAddress


def device_inventory_state(device):
    interface_ids = list(Interface.objects.filter(device=device).values_list('pk', flat=True))
    interface_ct = ContentType.objects.get_for_model(Interface)
    objects = [Device.objects.get(pk=device.pk)]
    for cls in (Interface, Module, ModuleBay, InventoryItem, ConsolePort, PowerPort, PowerOutlet):
        objects.extend(cls.objects.filter(device=device))
    for cls in (IPAddress, MACAddress):
        objects.extend(cls.objects.filter(assigned_object_type=interface_ct, assigned_object_id__in=interface_ids))
    objects.extend(Cable.objects.filter(terminations__termination_type=interface_ct, terminations__termination_id__in=interface_ids).distinct())
    state = {}
    for obj in objects:
        data = obj.serialize_object(exclude=['created', 'last_updated'])
        state[(obj._meta.label_lower, obj.pk)] = (str(obj)[:200], data)
    return state


def log_inventory_changes(device, before, after, link, source=None):
    from django.apps import apps
    request_id = uuid4()
    message = f'Zabbix inventory sync: {link.zabbixserver}; host {link.hostid}; {source or "host inventory"}'[:200]
    changed = 0
    for identity in sorted(before.keys() | after.keys()):
        previous = before.get(identity)
        current = after.get(identity)
        if previous == current:
            continue
        model, pk = identity
        action = 'create' if previous is None else 'delete' if current is None else 'update'
        content_type = ContentType.objects.get_for_model(apps.get_model(model))
        ObjectChange.objects.create(
            changed_object_type=content_type, changed_object_id=pk,
            related_object=None if model == 'dcim.device' else device,
            object_repr=(current or previous)[0], action=action,
            user_name='Zabbix inventory sync', request_id=request_id,
            message=message, prechange_data=previous[1] if previous else None,
            postchange_data=current[1] if current else None,
        )
        changed += 1
    return changed
