from django.utils.translation import gettext_lazy as _
from django.db import models

__all__ = ('ZabbixMaintenanceTagsEvalChoices',)


class ZabbixMaintenanceTagsEvalChoices(models.IntegerChoices):
    AND_OR = 0, _('And/Or')
    OR = 2, _('Or')
