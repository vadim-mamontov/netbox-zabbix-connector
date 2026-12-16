from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixTimePeriodMonthDateChoices',)


class ZabbixTimePeriodMonthDateChoices(models.IntegerChoices):
    MONTH = 1, _('Day of Month')
    WEEK = 2, _('Day of Week')
