from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixTimePeriodDayofWeekChoices',)


class ZabbixTimePeriodDayofWeekChoices(models.IntegerChoices):
    MONDAY = 1, _('Monday')
    TUESDAY = 2, _('Tuesday')
    WEDNESDAY = 4, _('Wednesday')
    THURSDAY = 8, _('Thursday')
    FRIDAY = 16, _('Friday')
    SATURDAY = 32, _('Saturday')
    SUNDAY = 64, _('Sunday')
