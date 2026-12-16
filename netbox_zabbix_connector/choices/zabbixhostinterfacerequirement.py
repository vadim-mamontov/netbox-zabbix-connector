from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('HostInterfaceRequirementChoices',)


class HostInterfaceRequirementChoices(models.IntegerChoices):
    NONE = 0, _('None')  # No interface required
    ANY = -1, _('Any')  # Any interface required
    AGENT = 1, _('Agent')
    SNMP = 2, _('SNMP')
    IPMI = 3, _('IPMI')
    JMX = 4, _('JMX')
