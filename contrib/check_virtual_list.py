"""Isolated django-tables2 check with a minimal DCIM table and endpoint fixture."""
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import Mock
import sys
import runpy
from django.conf import settings
root = Path(__file__).resolve().parents[1]/'netbox_zabbix_connector/templates'
settings.configure(SECRET_KEY='test',ROOT_URLCONF=__name__, INSTALLED_APPS=['django_tables2'], USE_I18N=False,
                   TEMPLATES=[{'BACKEND':'django.template.backends.django.DjangoTemplates','DIRS':[root], 'OPTIONS':{'loaders':[
                       ('django.template.loaders.locmem.Loader',{'dcim/interface.html':'{% block extra_controls %}Native{% endblock %}'}),
                       'django.template.loaders.filesystem.Loader']}}])
import django
django.setup()
import django_tables2 as tables


class Native(tables.Table):
    @property
    def name(self):
        return self.__class__.__name__

    connection = tables.Column()
    device = tables.Column()
    interface = tables.Column(accessor='name')
    reachable = tables.BooleanColumn(accessor='_path__is_active')

    class Meta:
        fields = ('device','interface','connection','reachable')

    def value_connection(self,value):
        return ', '.join(str(x) for x in value)


class Port:
    def __init__(self,pk):
        self.pk = pk
        self.name = 'port' + str(pk)
        self.device = 'router' + str(pk)
        self._path = self.wireless_link_id = None
    def __str__(self):
        return self.name
    def get_absolute_url(self):
        return '/interfaces/' + str(self.pk) + '/'


sys.modules['dcim.models'] = Obj(Interface=Port)
sys.modules['dcim.tables'] = Obj(InterfaceConnectionTable=Native)
sys.modules['dcim.views'] = Obj(InterfaceConnectionsListView=type('ListView',(),{}))
sys.modules['fixture.models'] = Obj(LogicalConnection=Mock())
source = Path(__file__).resolve().parents[1]/'netbox_zabbix_connector/interface_connections.py'
module = runpy.run_path(str(source),run_name='fixture.interface_connections')
a,b,c = Port(1),Port(2),Port(3)
c._path = Obj(destinations=[Port(4)], is_active=True)
table = module['InterfaceConnectionTable']([a,b,c])
a.virtual_outgoing = [Obj(interface_b=b)]
b.virtual_incoming = [Obj(interface_a=a)]
assert table.rows[0].get_cell('connection_type') == 'Virtual'
assert 'port2' in table.rows[0].get_cell('connection')
assert 'port1' in table.rows[1].get_cell('connection')
assert table.rows[2].get_cell('connection_type') == 'Physical'
assert 'port4' in table.rows[2].get_cell('connection')
assert 'port2' in list(table.as_values())[1]
print('Native list fixture: virtual, reverse, physical and export passed')

class DeviceInterfaceTable(Native):
    name = tables.TemplateColumn(template_code='{{ value }}')
    untagged_vlan = tables.Column()
    tagged_vlans = tables.Column()

    class Meta(Native.Meta):
        fields = ('name','connection','untagged_vlan','tagged_vlans')
        default_columns = ('name','connection')

    connection = tables.TemplateColumn(accessor='_path__destinations',template_code='{{ value.0 }}')

sys.modules['dcim.tables'].DeviceInterfaceTable = DeviceInterfaceTable
sys.modules['dcim.views'].DeviceInterfacesView = object
sys.modules['fixture.interface_connections'] = Obj(InterfaceConnectionTable=module['InterfaceConnectionTable'])
lag = runpy.run_path(str(source.with_name('lag_table.py')),run_name='fixture.lag_table')
a.type = b.type = 'lag'
b.device = Port(20)
device_table = lag['DeviceInterfaceTable']([a,c,Port(5)])
assert device_table.name == 'DeviceInterfaceTable'
assert device_table.Meta.default_columns == ('name','connection','untagged_vlan','tagged_vlans')
assert DeviceInterfaceTable.Meta.default_columns == ('name','connection')
a.tagged_vlans, a.untagged_vlan = '101, 102', '100'
for key in device_table.Meta.default_columns:
    device_table.columns[key]
assert device_table.rows[0].get_cell('name') == 'port1'
assert device_table.rows[0].get_cell('tagged_vlans') == '101, 102'
assert device_table.rows[0].get_cell('untagged_vlan') == '100'
assert 'port2' in device_table.rows[0].get_cell('connection')
assert 'port4' in device_table.rows[1].get_cell('connection')
assert device_table.rows[2].get_cell('connection')
assert table.rows[0].get_cell('connection_type') == 'Logical LAG'
print('Device interface tab LAG, cable and free port passed')

from django.urls import include, path
from django.template.loader import render_to_string
inner = [path('lag/<int:pk>/',lambda request,pk:None,name='lag_link')]
plugins = [path('connector/',include((inner,'netbox_zabbix_connector')))]
urlpatterns = [path('plugins/',include((plugins,'plugins')))]
a.virtual_outgoing[0].source = 'lag'
a.virtual_incoming = []
a.can_edit_lag = True
def check_action(port,expected):
    cell = str(device_table.rows[0].get_cell('connection'))
    page = render_to_string('netbox_zabbix_connector/lag_detail.html',
        dict(lag_port=port,lag_link=next(iter(port.virtual_outgoing),None),can_edit_lag=port.can_edit_lag))
    assert 'Native' in page
    for html in (page,cell):
        if expected:
            assert expected in html and 'href="/plugins/connector/lag/1/"' in html,html
        else:
            assert '/plugins/connector/lag/' not in html,html
check_action(a,'Connect logically')
assert '?disconnect=1' in device_table.rows[0].get_cell('connection')
assert '?disconnect=1' in render_to_string('netbox_zabbix_connector/lag_detail.html',
    dict(lag_port=a,lag_link=a.virtual_outgoing[0],can_edit_lag=True))
a.virtual_outgoing[0].source='manual_lag'
check_action(a,'Disconnect logical link')
a.virtual_outgoing=[]
check_action(a,'Connect logically')
a.can_edit_lag=False
check_action(a,None)
print('LAG toolbar and table actions passed for free, discovered, manual and view-only interfaces.')
