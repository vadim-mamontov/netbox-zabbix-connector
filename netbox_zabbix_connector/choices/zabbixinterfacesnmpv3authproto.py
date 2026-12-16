from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixInterfaceSNMPV3AuthProtoChoices',)


class ZabbixInterfaceSNMPV3AuthProtoChoices(models.IntegerChoices):
    MD5 = 0, _('MD5')
    SHA1 = 1, _('SHA1')
    SHA224 = 2, _('SHA224')
    SHA256 = 3, _('SHA256')
    SHA384 = 4, _('SHA384')
    SHA512 = 5, _('SHA512')
