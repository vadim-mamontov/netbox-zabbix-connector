"""Serialize manual changes with the batch topology pass."""
from django.core.exceptions import ValidationError, PermissionDenied
from django.db import transaction
from django.utils.translation import gettext_lazy as _
from dcim.models import Interface
from netbox_zabbix_connector.models import LogicalConnection, ZabbixInventorySyncSettings
from .subnet_peers import free


@transaction.atomic
def set_lag(user, local_id, remote_id, disconnect=False):
    ids = sorted([local_id, remote_id])
    ZabbixInventorySyncSettings.objects.select_for_update().only('pk').get(pk=1)
    ports = list(Interface.objects.select_for_update().filter(type='lag',pk__in=ids).order_by('pk'))
    if len(ports) != 2 or ports[0].device_id == ports[1].device_id:
        raise ValidationError(_('Choose LAG interfaces on two different devices.'))
    for action in ('view','change'):
        if Interface.objects.restrict(user,action).filter(pk__in=ids).count() != 2:
            raise PermissionDenied
    records = LogicalConnection.objects.select_for_update().for_interfaces(ids)
    pair = records.filter(interface_a_id=ids[0],interface_b_id=ids[1]).first()
    if disconnect:
        if not pair or pair.source not in ('manual_lag','lag','ipv4_30') or pair.status != 'active':
            raise ValidationError(_('This connection has changed. Reload the page.'))
        pair.status = 'disabled'
        # A user override survives Zabbix unlinking and removal of learned IPs.
        pair.source, pair.owner = 'manual_lag', None
        pair.address_a = pair.address_b = pair.vrf = None
        pair.prefix = 'LAG'
        pair.save(update_fields=['status','source','owner','address_a','address_b','vrf','prefix'])
        return
    if not all(free(p) for p in ports) or records.filter(status='active').exclude(
            interface_a_id=ids[0],interface_b_id=ids[1]).exists():
        raise ValidationError(_('One of these interfaces already has a connection.'))
    LogicalConnection.objects.update_or_create(
        interface_a_id=ids[0], interface_b_id=ids[1],
        defaults=dict(owner=None, source='manual_lag', status='active', prefix='LAG',
                      address_a=None,address_b=None,vrf=None,last_verified=None))
