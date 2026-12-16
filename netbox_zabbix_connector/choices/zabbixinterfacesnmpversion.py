from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixHostInterfaceSNMPVersionChoices',)


class ZabbixHostInterfaceSNMPVersionChoices(models.IntegerChoices):
    SNMPV1 = 1, _('SNMPv1')
    SNMPV2 = 2, _('SNMPv2')
    SNMPV3 = 3, _('SNMPv3')
