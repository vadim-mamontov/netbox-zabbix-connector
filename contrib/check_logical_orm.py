"""Exercise actual ORM sync and list queries using a small in-memory NetBox schema."""
import sys
import types
from pathlib import Path
from unittest.mock import Mock
from django.conf import settings

root = Path(__file__).resolve().parents[1]/'netbox_zabbix_connector'
for name in ('dcim','ipam','netbox_zabbix_connector'):
    mod = types.ModuleType(name)
    mod.__file__ = str(root/'__init__.py')
    mod.__path__ = []
    sys.modules[name] = mod
settings.configure(SECRET_KEY='test',DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}},
                   INSTALLED_APPS=['django.contrib.contenttypes','django_tables2','dcim','ipam','netbox_zabbix_connector'])
import django
django.setup()
from django.db import connection, models
from django.test.utils import CaptureQueriesContext
from django.contrib.contenttypes.models import ContentType
from types import SimpleNamespace as Obj


class Access(models.QuerySet):
    def restrict(self,user,action):
        return self


class Device(models.Model):
    objects = Access.as_manager()
    class Meta:
        app_label = 'dcim'


class PathRecord(models.Model):
    is_complete = models.BooleanField()
    class Meta:
        app_label = 'dcim'


class Interface(models.Model):
    objects = Access.as_manager()
    device = models.ForeignKey(Device,on_delete=models.CASCADE)
    name = models.CharField(max_length=60,default='port')
    type = models.CharField(max_length=30,default='other')
    lag = models.ForeignKey('self',on_delete=models.SET_NULL,null=True,blank=True)
    cable = models.IntegerField(null=True,blank=True)
    @property
    def cable_id(self):
        return self.cable
    wireless_link = models.IntegerField(null=True,blank=True)
    mark_connected = models.BooleanField(default=False)
    _path = models.ForeignKey(PathRecord,on_delete=models.SET_NULL,null=True,blank=True)
    class Meta:
        app_label = 'dcim'


class VRF(models.Model):
    class Meta:
        app_label = 'ipam'


class IPAddress(models.Model):
    objects = Access.as_manager()
    address = models.CharField(max_length=60)
    vrf = models.ForeignKey(VRF,on_delete=models.CASCADE,null=True)
    assigned_object_type = models.ForeignKey(ContentType,on_delete=models.CASCADE)
    assigned_object_id = models.IntegerField()
    status = models.CharField(max_length=12,default='active')
    class Meta:
        app_label = 'ipam'


class ZabbixDeviceLink(models.Model):
    device = models.ForeignKey(Device,on_delete=models.CASCADE)
    parent = models.IntegerField(null=True,blank=True)
    class Meta:
        app_label = 'netbox_zabbix_connector'


sys.modules['dcim.models'] = Obj(Interface=Interface,Device=Device)
sys.modules['ipam.models'] = Obj(IPAddress=IPAddress)
import django_tables2 as tables
class Native(tables.Table):
    class Meta:
        model=Interface
sys.modules['dcim.tables'] = Obj(InterfaceConnectionTable=Native)
sys.modules['dcim.views'] = Obj(InterfaceConnectionsListView=object)
sys.modules['netbox_zabbix_connector'].__path__ = [str(root)]
for pkg in ('models','utils'):
    mod=types.ModuleType('netbox_zabbix_connector.'+pkg)
    mod.__path__=[str(root/pkg)]
    sys.modules[mod.__name__]=mod
from netbox_zabbix_connector.models.logical_connection import LogicalConnection
models_mod=sys.modules['netbox_zabbix_connector.models']
models_mod.LogicalConnection=LogicalConnection
models_mod.ZabbixDeviceLink=ZabbixDeviceLink
from netbox_zabbix_connector.utils.logical_links import sync_logical_links
from netbox_zabbix_connector.interface_connections import VirtualConnectionsView
with connection.schema_editor() as editor:
    for model in (ContentType,Device,PathRecord,Interface,VRF,IPAddress,ZabbixDeviceLink,LogicalConnection):
        editor.create_model(model)
connection.connection.create_function('MASKLEN',1,lambda s:int(s.split('/')[1]))
ct=ContentType.objects.get_for_model(Interface)
for i in [1,2]:
    Device.objects.create(pk=i)
    ZabbixDeviceLink.objects.create(device_id=i)
from ipaddress import IPv4Address
for i in range(1000):
    for offset in (1,2):
        port=Interface.objects.create(device_id=offset)
        IPAddress.objects.create(address=str(IPv4Address(167772160+i*4+offset))+'/30',assigned_object_id=port.pk,assigned_object_type=ct)
log=Mock()
assert sync_logical_links({1,2},log)==(1000,0)
assert sync_logical_links({1,2},log)==(0,0)
assert LogicalConnection.objects.count()==1000
request=Obj(user=Obj(has_perm=lambda p:True))
with CaptureQueriesContext(connection) as q:
    records=list(VirtualConnectionsView().get_queryset(request).order_by('pk')[:50])
    assert len(records)==50
    assert records[0].virtual_outgoing[0].interface_b.pk==2
    assert records[1].virtual_incoming[0].interface_a.pk==1
assert len(q)==3,len(q)
with CaptureQueriesContext(connection) as q:
    edges=list(LogicalConnection.objects.active().visible_to(request.user).for_interfaces(range(1,1001)).values_list('interface_a_id','interface_b_id'))
    assert len(edges)==500
assert len(q)==1
Interface.objects.filter(pk=1).update(mark_connected=True)
assert LogicalConnection.objects.active().count()==999
assert sync_logical_links({1},log)==(0,0)
assert sync_logical_links({1,2},log)==(0,1)
Interface.objects.filter(pk=1).update(mark_connected=False)
assert sync_logical_links({1,2},log)==(0,0)
assert LogicalConnection.objects.active().count()==1000
print('1000 links: 3 queries for 50 interface records, 1 query for 500 map edges. Retry and stale recovery passed.')
