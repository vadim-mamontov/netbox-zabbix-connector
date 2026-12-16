from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixInterfaceTypeChoices',)


class ZabbixInterfaceTypeChoices(models.IntegerChoices):
    DEFAULT = 1, _('Default')
    NOTDEFAULT = 0, _('Not Default')
