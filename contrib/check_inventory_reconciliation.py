from django.db import transaction
from dcim.models import Device, Interface
from netbox_zabbix_connector.models import ZabbixDeviceLink, ZabbixServer
from netbox_zabbix_connector.utils.inventory_sync import _sync_device

with transaction.atomic():
    sample = Device.objects.first()
    d = Device.objects.create(name='inventory-reconciliation-check', site=sample.site, role=sample.role, device_type=sample.device_type)
    link = ZabbixDeviceLink.objects.create(device=d, zabbixserver=ZabbixServer.objects.first(), hostid='reconciliation-check', host='check')
    existing = Interface.objects.create(device=d, name='Ethernet1', type='other')
    manual = Interface.objects.create(device=d, name='manual-interface', type='other')
    def snapshot(name='Ethernet1', rows=None):
        return {'std.snmp.inventory.interfaces.json': {'rows': rows if rows is not None else [{'if_index': 1, 'interface': name}]}}
    _sync_device(link, {}, snapshot(), allow_delete=True)
    assert Interface.objects.filter(device=d).count() == 2
    _sync_device(link, {}, snapshot('Ethernet-renamed'), allow_delete=True)
    assert Interface.objects.get(pk=existing.pk).name == 'Ethernet-renamed'
    assert Interface.objects.filter(device=d).count() == 2
    _sync_device(link, {}, snapshot(rows=[]), allow_delete=False)
    assert Interface.objects.filter(pk=existing.pk).exists()
    _sync_device(link, {}, snapshot(rows=[]), allow_delete=True)
    assert not Interface.objects.filter(pk=existing.pk).exists()
    assert Interface.objects.filter(pk=manual.pk).exists()
    _sync_device(link, {'serialno_a': 'partial-inventory-serial'}, {}, allow_delete=False)
    d.refresh_from_db()
    assert d.serial == 'partial-inventory-serial'
    assert Interface.objects.filter(pk=manual.pk).exists()
    print('PASS: partial host inventory without JSON')
    print('PASS: reuse, rename, deletion guard, stale removal, manual object preservation')
    transaction.set_rollback(True)
