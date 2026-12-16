from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixInterfaceSNMPV3PrivProtoChoices',)


class ZabbixInterfaceSNMPV3PrivProtoChoices(models.IntegerChoices):
    DES = 0, _('DES')
    AES128 = 1, _('AES128')
    AES192 = 2, _('AES192')
    AES256 = 3, _('AES256')
    AES192C = 4, _('AES192C')
    AES256C = 5, _('AES256C')
