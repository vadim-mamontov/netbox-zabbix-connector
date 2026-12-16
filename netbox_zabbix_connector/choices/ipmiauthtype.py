from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('IPMIAuthTypeChoices',)


class IPMIAuthTypeChoices(models.IntegerChoices):
    DEFAULT = -1, _('Default')
    NONE = 0, _('None')
    MD2 = 1, _('MD2')
    MD5 = 2, _('MD5')
    STRAIGHT = 4, _('Straight')
    OEM = 5, _('OEM')
    RMCP_PLUS = 6, _('RMCP+')
