from django.utils.translation import gettext_lazy as _
from django.db import models


class ZabbixInventorySyncSettings(models.Model):
    """Singleton controls for periodic linked-host inventory imports."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    enabled = models.BooleanField(default=True)
    interval_minutes = models.PositiveIntegerField(default=60)
    default_site = models.ForeignKey('dcim.Site', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    default_device_type = models.ForeignKey('dcim.DeviceType', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    default_role = models.ForeignKey('dcim.DeviceRole', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    last_run = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _('Zabbix inventory sync settings')

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
