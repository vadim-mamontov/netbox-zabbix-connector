from django.utils.translation import gettext_lazy as _
from django.db import models


class ZabbixInventorySyncSettings(models.Model):
    """Singleton controls for periodic linked-host inventory imports."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    log_level = models.CharField(max_length=10, default='info', choices=[
        ('debug', _('Debug')), ('info', _('Info')), ('warning', _('Warning')), ('error', _('Error'))])
    topology_state = models.JSONField(default=dict, editable=False)
    enabled = models.BooleanField(default=True)
    interval_minutes = models.PositiveIntegerField(default=60)
    snapshot_max_age_minutes = models.PositiveIntegerField(default=30)
    mac_max_skew_minutes = models.PositiveIntegerField(default=5)
    default_site = models.ForeignKey('dcim.Site', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    default_device_type = models.ForeignKey('dcim.DeviceType', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    default_role = models.ForeignKey('dcim.DeviceRole', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    sync_dependent_icmp = models.BooleanField(default=False)
    sync_existing_icmp = models.BooleanField(default=False)
    icmp_groups = models.JSONField(default=list, blank=True)
    icmp_templates = models.JSONField(default=list, blank=True)
    icmp_types = models.JSONField(default=list, blank=True)
    last_run = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = _('Zabbix inventory sync settings')

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.defer('topology_state').get_or_create(pk=1)
        return obj
