from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixTLSChoices',)


class ZabbixTLSChoices(models.IntegerChoices):
    NO_ENCRYPTION = 1, _('No Encryption')
    PSK = 2, _('Pre-Shared key')
    CERT = 4, _('Certificate')
