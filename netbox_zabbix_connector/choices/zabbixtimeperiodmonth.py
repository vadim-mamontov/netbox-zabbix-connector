from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixTimePeriodMonthChoices',)


class ZabbixTimePeriodMonthChoices(models.IntegerChoices):
    JANUARY = 1, _('January')
    FEBRUARY = 2, _('February')
    MARCH = 4, _('March')
    APRIL = 8, _('April')
    MAY = 16, _('May')
    JUNE = 32, _('June')
    JULI = 64, _('Juli')
    AUGUST = 128, _('August')
    SEPTEMBER = 256, _('September')
    OCTOBER = 512, _('October')
    NOVEMBER = 1024, _('November')
    DECEMBER = 2048, _('December')
