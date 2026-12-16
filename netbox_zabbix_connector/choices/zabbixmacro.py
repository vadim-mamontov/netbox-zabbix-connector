from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixMacroTypeChoices',)


class ZabbixMacroTypeChoices(models.TextChoices):
    TEXT = '0', _('Text macro')
    SECRET = '1', _('Secret macro')
    VAULT = '2', _('Vault secret')
