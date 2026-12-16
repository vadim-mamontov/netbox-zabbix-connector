from django.utils.translation import gettext_lazy as _
# choices/severitychoices.py
from django.db import models


class SeverityChoices(models.IntegerChoices):
    NOT_CLASSIFIED = 0, _('Not classified')
    INFORMATION = 1, _('Information')
    WARNING = 2, _('Warning')
    AVERAGE = 3, _('Average')
    HIGH = 4, _('High')
    DISASTER = 5, _('Disaster')


SEVERITY_CSS = {
    SeverityChoices.NOT_CLASSIFIED: 'secondary',
    SeverityChoices.INFORMATION: 'info',
    SeverityChoices.WARNING: 'warning',
    SeverityChoices.AVERAGE: 'primary',
    SeverityChoices.HIGH: 'danger',
    SeverityChoices.DISASTER: 'danger',
}


def severity_css(value_or_member, default='secondary'):
    member = value_or_member if isinstance(value_or_member, SeverityChoices) else SeverityChoices(value_or_member)
    return SEVERITY_CSS.get(member, default)
