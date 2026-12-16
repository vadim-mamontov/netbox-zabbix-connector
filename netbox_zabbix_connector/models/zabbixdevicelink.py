from django.db import models
from django.db.models import Q

from dcim.models import Device
from netbox.models import NetBoxModel


__all__ = ('ZabbixDeviceLink',)


class ZabbixDeviceLink(NetBoxModel):
    """A durable association between one NetBox device and a Zabbix host."""

    device = models.ForeignKey(Device, on_delete=models.CASCADE, related_name='zabbix_links')
    zabbixserver = models.ForeignKey('netbox_zabbix_connector.ZabbixServer', on_delete=models.CASCADE, related_name='device_links')
    hostid = models.CharField(max_length=32)
    host = models.CharField(max_length=255)
    name = models.CharField(max_length=255, blank=True)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='dependent_hosts')
    is_icmp = models.BooleanField(default=False)
    inventory_objects = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ('device__name', 'parent_id', 'host')
        constraints = [
            models.UniqueConstraint(fields=('zabbixserver', 'hostid'), name='zbx_device_link_unique_remote_host'),
            models.UniqueConstraint(fields=('device',), condition=Q(parent__isnull=True), name='zbx_device_link_one_main_host'),
        ]

    def __str__(self):
        return f'{self.device} ↔ {self.zabbixserver}: {self.name or self.host}'
