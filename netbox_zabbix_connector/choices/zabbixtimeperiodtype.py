from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixTimePeriodTypeChoices',)


class ZabbixTimePeriodTypeChoices(models.IntegerChoices):
    ONE_TIME = 0, _('One time only')
    DAILY = 2, _('Daily')
    WEEKLY = 3, _('Weekly')
    MONTHLY = 4, _('Monthly')
