from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixHostInterfaceTypeChoices',)


class ZabbixHostInterfaceTypeChoices(models.IntegerChoices):
    AGENT = 1, _('Agent')
    SNMP = 2, _('SNMP')
    IPMI = 3, _('IPMI')
    JMX = 4, _('JMX')
