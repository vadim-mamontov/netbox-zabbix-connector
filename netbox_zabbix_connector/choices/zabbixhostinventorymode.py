from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixHostInventoryModeChoices',)


class ZabbixHostInventoryModeChoices(models.IntegerChoices):
    DISABLED = -1, _('Disabled')
    MANUAL = 0, _('Manual')
    AUTOMATIC = 1, _('Automatic')
