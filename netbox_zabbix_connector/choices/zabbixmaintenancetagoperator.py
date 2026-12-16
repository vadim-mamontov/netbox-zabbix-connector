from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixMaintenanceTagOperatorChoices',)


class ZabbixMaintenanceTagOperatorChoices(models.IntegerChoices):
    EQUALS = 0, _('Equals')
    CONTAINS = 2, _('Contains')
