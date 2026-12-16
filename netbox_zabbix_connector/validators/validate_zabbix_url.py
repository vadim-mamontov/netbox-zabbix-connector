from django.utils.translation import gettext_lazy as _
import ipaddress
import re
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator


_SINGLE_LABEL_HOST = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$')
_http_url_validator = URLValidator(schemes=('http', 'https'))


def validate_zabbix_url(value):
    """Validate an HTTP(S) Zabbix URL, including internal single-label hosts."""
    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except (TypeError, ValueError):
        raise ValidationError(_('Enter a valid URL.'), code='invalid')

    if parsed.scheme.lower() not in {'http', 'https'} or not parsed.netloc or not hostname or parsed.username or parsed.password:
        raise ValidationError(_('Enter a valid HTTP or HTTPS URL.'), code='invalid')

    try:
        ipaddress.ip_address(hostname)
        is_ip_address = True
    except ValueError:
        is_ip_address = False

    if '.' in hostname or is_ip_address:
        _http_url_validator(value)
        return

    if not _SINGLE_LABEL_HOST.fullmatch(hostname):
        raise ValidationError(_('Enter a valid URL.'), code='invalid')

    normalized_host = f'{hostname}.internal'
    if port is not None:
        normalized_host = f'{normalized_host}:{port}'
    normalized = parsed._replace(netloc=normalized_host).geturl()
    _http_url_validator(normalized)
