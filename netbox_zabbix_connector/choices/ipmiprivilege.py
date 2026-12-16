from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('IPMIPrivilegeChoices',)


class IPMIPrivilegeChoices(models.IntegerChoices):
    CALLBACK = 1, _('Callback')
    USER = 2, _('User')
    OPERATOR = 3, _('Operator')
    ADMIN = 4, _('Admin')
    OEM = 5, _('Oem')
