from django.utils.translation import gettext_lazy as _
from django.db import models

from netbox.models import NetBoxModel

from netbox_zabbix_connector.models import SyncInfoModel
from netbox_zabbix_connector.validators.validate_zabbix_url import validate_zabbix_url


__all__ = ('ZabbixServer',)


class ZabbixServer(SyncInfoModel, NetBoxModel):
    name = models.CharField(blank=False)
    description = models.CharField(blank=True)
    url = models.CharField(blank=False, max_length=200, validators=[validate_zabbix_url])
    token = models.CharField(blank=False)
    validate_certs = models.BooleanField(default=True)
    sync_enabled = models.BooleanField(default=True)
    skip_version_check = models.BooleanField(default=False)

    class Meta:
        verbose_name = _('Zabbix Server')
        verbose_name_plural = _('Zabbix Servers')
        ordering = ('-created',)

        constraints = [
            models.UniqueConstraint(
                fields=['name'],
                name='%(app_label)s_%(class)s_unique__name',
                violation_error_message='The Zabbix Server name must be unique',
            ),
            models.UniqueConstraint(
                fields=['url'],
                name='%(app_label)s_%(class)s_unique__url',
                violation_error_message='The Zabbix Server URL must be unique',
            ),
        ]

    def __str__(self):
        return self.name
