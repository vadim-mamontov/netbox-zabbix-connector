from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixTimePeriodDayofWeekOptionChoices',)


class ZabbixTimePeriodDayofWeekOptionChoices(models.IntegerChoices):
    FIRST = 1, _('First')
    SECOND = 2, _('Second')
    THIRD = 3, _('Third')
    FORTH = 4, _('Forth')
    LAST = 5, _('Last')
