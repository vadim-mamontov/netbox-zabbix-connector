"""Persisted topology for the interface connections list and map consumers."""
from django.db import models
from django.db.models import F, Q

__all__ = ('LogicalConnection',)


class ConnectionQuerySet(models.QuerySet):
    def active(self):
        return self.filter(status='active', interface_a__cable__isnull=True, interface_b__cable__isnull=True,
                           interface_a__wireless_link__isnull=True, interface_b__wireless_link__isnull=True,
                           interface_a___path__isnull=True, interface_b___path__isnull=True,
                           interface_a__mark_connected=False, interface_b__mark_connected=False).filter(Q(source__in=('lag','manual_lag')) | Q(
                           address_a__status='active', address_b__status='active',
                           address_a__assigned_object_id=F('interface_a_id'),
                           address_b__assigned_object_id=F('interface_b_id')))

    def for_interfaces(self, ids):
        ids = tuple(ids)
        return self.filter(Q(interface_a_id__in=ids) | Q(interface_b_id__in=ids))

    def visible_to(self, user):
        from dcim.models import Device, Interface
        from ipam.models import IPAddress
        devices = Device.objects.restrict(user, 'view').values('pk')
        ports = Interface.objects.restrict(user, 'view').filter(device_id__in=devices).values('pk')
        ips = IPAddress.objects.restrict(user, 'view').values('pk')
        return self.filter(interface_a_id__in=ports, interface_b_id__in=ports).filter(
            Q(source__in=('lag','manual_lag')) | Q(address_a_id__in=ips, address_b_id__in=ips))


class LogicalConnection(models.Model):
    owner = models.ForeignKey('netbox_zabbix_connector.ZabbixDeviceLink', null=True, on_delete=models.CASCADE, related_name='+')
    interface_a = models.ForeignKey('dcim.Interface', on_delete=models.CASCADE, related_name='zbx_virtual_a')
    interface_b = models.ForeignKey('dcim.Interface', on_delete=models.CASCADE, related_name='zbx_virtual_b')
    address_a = models.ForeignKey('ipam.IPAddress', null=True, on_delete=models.CASCADE, related_name='+')
    address_b = models.ForeignKey('ipam.IPAddress', null=True, on_delete=models.CASCADE, related_name='+')
    vrf = models.ForeignKey('ipam.VRF', null=True, blank=True, on_delete=models.CASCADE, related_name='+')
    prefix = models.CharField(max_length=64, db_index=True)
    connection_type = models.CharField(max_length=24, default='virtual', db_index=True)
    source = models.CharField(max_length=24, default='ipv4_30')
    status = models.CharField(max_length=16, default='active', choices=[
        ('active', 'Active'), ('stale', 'Stale'), ('disabled', 'Disabled')])
    last_verified = models.DateTimeField(null=True, blank=True)

    objects = ConnectionQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=('interface_a', 'interface_b'), name='zbx_logical_pair'),
            models.CheckConstraint(condition=Q(interface_a__lt=F('interface_b')), name='zbx_logical_order'),
        ]
        indexes = [
            models.Index(fields=['status', 'source'], name='zbx_logic_state'),
            models.Index(fields=['vrf', 'prefix'], name='zbx_logic_subnet'),
        ]

    def __str__(self):
        return f'{self.interface_a_id} ↔ {self.interface_b_id} ({self.prefix})'
