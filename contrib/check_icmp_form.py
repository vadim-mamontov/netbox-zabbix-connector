from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock
import sys, runpy
from django.conf import settings
settings.configure(SECRET_KEY='test', USE_I18N=False)
import django
django.setup()
from django.db import models

class Policy(models.Model):
    class Meta:
        app_label = 'fixture'
    enabled = models.BooleanField(default=True)
    log_level = models.CharField(max_length=10)
    interval_minutes = models.IntegerField()
    snapshot_max_age_minutes = models.IntegerField()
    mac_max_skew_minutes = models.IntegerField()
    default_site = models.CharField(blank=True)
    default_device_type = models.CharField(blank=True)
    default_role = models.CharField(blank=True)
    sync_dependent_icmp = models.BooleanField(default=False)
    sync_existing_icmp = models.BooleanField(default=False)
    icmp_groups = models.JSONField(default=list,blank=True)
    icmp_templates = models.JSONField(default=list,blank=True)
    icmp_types = models.JSONField(default=list,blank=True)

server = Mock(pk=1)
server.name = 'demo'
objects = Mock()
objects.exclude.return_value.exists.return_value = False
from unittest.mock import MagicMock
objects.restrict.return_value = MagicMock()
objects.restrict.return_value.__iter__.return_value = [server]
api = Mock()
api.hostgroup.get.return_value = [dict(groupid='1', name='ICMP')]
api.template.get.return_value = [dict(templateid='2', name='Ping')]
interface = Mock()
interface._meta.get_field.return_value.flatchoices = [('virtual','Virtual')]
sys.modules['dcim.models'] = Obj(Interface=interface)
app = 'netbox_zabbix_connector'
sys.modules[app+'.models'] = Obj(ZabbixInventorySyncSettings=Policy, ZabbixServer=Obj(objects=objects))
sys.modules[app+'.settings'] = Obj(get_plugin_settings=lambda: Obj(inventory_scheduler_interval_minutes=1))
from contextlib import nullcontext
sys.modules[app+'.utils.zabbixconnection'] = Obj(ZabbixConnection=lambda s: nullcontext(api))
Form = runpy.run_path(str(Path(__file__).resolve().parents[1]/app/'forms/inventory_sync.py'))['InventorySyncSettingsForm']
base = dict(interval_minutes=60,log_level='info',snapshot_max_age_minutes=30,mac_max_skew_minutes=5)
options = dict(sync_dependent_icmp='on',sync_existing_icmp='on',icmp_groups=['1:1'],icmp_templates=['1:2'],icmp_types=['wireguard','nb:virtual'])
user = Mock()
user.has_perm.return_value = True
def make(data,instance=None):
    import django.forms
    # The fixture uses plain fields for unrelated NetBox defaults.
    from django.forms import CharField
    CharField.queryset = Mock()
    return Form(data,instance=instance,user=user)
assert not make(base | dict(sync_dependent_icmp='on')).is_valid()
f=make(base | options)
assert f.is_valid(), f.errors
obj=f.save(commit=False)
assert obj.sync_existing_icmp and obj.icmp_types == options['icmp_types']
manual = dict(icmp_groups=['1:1'], icmp_templates=['1:2'])
assert not make(base | dict(icmp_groups=['1:1'])).is_valid()
f=make(base | manual)
assert f.is_valid(), f.errors
saved = f.save(commit=False)
assert saved.icmp_groups == ['1:1'] and saved.icmp_templates == ['1:2'] and not saved.sync_dependent_icmp
f=make(base,saved)
assert f.is_valid() and not saved.icmp_groups and not saved.icmp_templates
f=make(base | manual,obj)
assert f.is_valid(), f.errors
assert not obj.sync_existing_icmp and not obj.sync_dependent_icmp and obj.icmp_groups==['1:1']
user.has_perm.return_value=False
f=make(base | options,obj)
assert f.is_valid(), f.errors
assert not obj.sync_dependent_icmp
print('ICMP form validation, save, disable and restricted access passed')
