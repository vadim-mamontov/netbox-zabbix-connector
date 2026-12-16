from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixInterfaceSNMPV3SecurityLevelChoices',)


class ZabbixInterfaceSNMPV3SecurityLevelChoices(models.IntegerChoices):
    NOAUTHNOPRIV = 0, _('noAuthNoPriv')
    AUTHNOPRIV = 1, _('authNoPriv')
    AUTHPRIV = 2, _('authPriv')
