"""Translate presentation explanations without changing matching identifiers."""
from django import template
from django.utils.translation import gettext

register = template.Library()


@register.filter
def sync_explanation(value):
    # Matching reasons also drive suggestion logic. Translate only at rendering.
    parts = []
    for part in str(value or '').split('; '):
        for prefix in (
            'No existing device type matched Zabbix model values: ',
            'Ambiguous device type match; review model/manufacturer: ',
            'device type matched Zabbix model/vendor: ',
            'manufacturer: ',
            'configured default ',
        ):
            if part.startswith(prefix):
                part = gettext(prefix) + gettext(part[len(prefix):])
                break
        else:
            part = ', '.join(gettext(item) for item in part.split(', '))
        parts.append(part)
    return '; '.join(parts)
