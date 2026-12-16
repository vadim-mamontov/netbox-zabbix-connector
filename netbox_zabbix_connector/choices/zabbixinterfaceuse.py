from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixInterfaceUseChoices',)


class ZabbixInterfaceUseChoices(models.IntegerChoices):
    DNS = 0, _('DNS')
    IP = 1, _('IP')
