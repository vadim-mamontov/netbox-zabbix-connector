"""Sample-only language regression check; run via NetBox manage.py shell.

Uses a temporary user and rolls all local test changes back. Zabbix reads only.
"""
from pathlib import Path
from uuid import uuid4
from django.conf import settings
from django.db import transaction
from django.template import Engine
from django.test import Client, override_settings
from django.urls import reverse
from django.utils.translation import override, gettext
from users.models import User
from dcim.models import Device
from netbox_zabbix_connector.forms.bulksync import ToZabbixForm
from netbox_zabbix_connector.forms.inventory_sync import InventorySyncSettingsForm
from netbox_zabbix_connector.navigation import menu
from netbox_zabbix_connector.models import ZabbixServer
import netbox_zabbix_connector

root = Path(netbox_zabbix_connector.__file__).parent
paths = list((root / 'templates').rglob('*.html'))
for path in paths:
    Engine.get_default().from_string(path.read_text())
print('Compiled templates:', len(paths))

with transaction.atomic(), override_settings(ALLOWED_HOSTS=['testserver', 'localhost']):
    password = uuid4().hex
    user = User.objects.create_superuser('translation-check-' + uuid4().hex[:10], password=password)
    device = Device.objects.order_by('pk').first()
    server = ZabbixServer.objects.first()
    assert device and server, 'Sample device/server required'
    base = '/plugins/netbox-zabbix-connector/'
    for lang, save, host, connector, searching in (
        ('ru', 'Сохранить', 'Узел Zabbix', 'Коннектор Zabbix', 'Поиск'),
        ('uk', 'Зберегти', 'Вузол Zabbix', 'Конектор Zabbix', 'Пошук'),
        ('en', 'Save', 'Zabbix host', 'Zabbix Connector', 'Searching'),
    ):
        user.config.set('locale.language', lang, commit=True)
        client = Client()
        login = client.post(reverse('login'), {'username': user.username, 'password': password})
        assert login.status_code == 302, login.status_code
        assert client.cookies[settings.LANGUAGE_COOKIE_NAME].value == lang
        with override(lang):
            assert gettext('Save') == save
            assert str(ToZabbixForm.base_fields['hostid'].label) == host
            assert str(menu.label) == connector
            assert 'inventory_scheduler_interval_minutes' in str(InventorySyncSettingsForm().fields['interval_minutes'].help_text)
        for url in (
            base + 'inventory-sync/',
            base + 'sync-to-zabbix/',
            base + 'sync-from-zabbix/',
            f'/dcim/devices/{device.pk}/zabbix/',
            f'/dcim/devices/{device.pk}/zabbix_ops/',
            base + f'zabbixserver/{server.pk}/edit/',
            base + f'device/{device.pk}/link/?link=1&server={server.pk}',
        ):
            response = client.get(url)
            assert response.status_code == 200, (lang, url, response.status_code)
            html = response.content.decode()
            assert connector in html, (lang, url, 'menu')
            assert '{% translate' not in html and '{% blocktranslate' not in html
            if 'device/' in url and '/link/' in url:
                assert searching in html, (lang, 'dynamic search')
                assert 'Searching\\u2026' not in html
        response = client.post(base + 'sync-to-zabbix/', {'server': server.pk, 'selected': [str(device.pk)]})
        assert response.status_code == 200
        assert host in response.content.decode(), lang
        print('PASS preference login, menu, forms, pages, JS:', lang)
    transaction.set_rollback(True)
print('Language checks passed; temporary user rolled back.')

