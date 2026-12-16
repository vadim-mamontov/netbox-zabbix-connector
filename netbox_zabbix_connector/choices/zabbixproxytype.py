from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixProxyTypeChoices',)


class ZabbixProxyTypeChoices(models.IntegerChoices):
    ACTIVE = 0, _('Active')
    PASSIVE = 1, _('Passive')
