"""Check both upgrade paths on an isolated in-memory database."""
import runpy
from pathlib import Path
from django.conf import settings
settings.configure(SECRET_KEY='test',DATABASES={'default':{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}})
import django
django.setup()
from django.db import connection, models
from django.db.migrations.state import ModelState,ProjectState

app = 'netbox_zabbix_connector'
root = Path(__file__).resolve().parents[1]/app/'migrations'
state = ProjectState()
for label,name,fields in [('dcim','Interface',{'device_id':models.IntegerField()}),
                          ('ipam','VRF',{}),
                          (app,'ZabbixInventorySyncSettings',{}),
                          ('ipam','IPAddress',{'vrf_id':models.IntegerField(null=True)}),
                          (app,'ZabbixDeviceLink',{'device_id':models.IntegerField(),'parent_id':models.IntegerField(null=True)})]:
    state.add_model(ModelState(label,name,[('id',models.AutoField(primary_key=True)),*fields.items()]))
    with connection.schema_editor() as editor:
        editor.create_model(state.apps.get_model(label,name))


def apply(name,old):
    migration = runpy.run_path(str(root/(name+'.py')))['Migration'](name,app)
    with connection.schema_editor() as editor:
        return migration.apply(old,editor)


def verify():
    assert app+'_zabbixlogicallink' not in connection.introspection.table_names()


if __name__ == '__main__':
    import sys
    if '--fresh' in sys.argv:
        state = apply('0018_squashed_0019_virtual_connections',state)
        assert state.apps.get_model(app,'ZabbixDeviceLink').objects.create(device_id=1).virtual_connections == []
    else:
        state = apply('0018_logical_links',state)
        for n in (1,2):
            state.apps.get_model('dcim','Interface').objects.create(pk=n,device_id=n)
            state.apps.get_model('ipam','IPAddress').objects.create(pk=n)
        state.apps.get_model(app,'ZabbixDeviceLink').objects.create(device_id=2)
        state.apps.get_model(app,'ZabbixLogicalLink').objects.create(interface_a_id=1,interface_b_id=2,
            address_a_id=1,address_b_id=2,network='192.0.2.0/30')
        state = apply('0019_virtual_connections',state)
        assert state.apps.get_model(app,'ZabbixDeviceLink').objects.get().virtual_connections == [[1,2,1,2,'192.0.2.0/30']]
    verify()
    state = apply('0020_logical_connection',state)
    state = apply('0021_remove_virtual_connections_json',state)
    state = apply('0022_topology',state)
    assert state.apps.get_model(app,'ZabbixInventorySyncSettings').objects.create().log_level == 'info'
    state = apply('0023_manual_lag',state)
    state = apply('0024_inventory_freshness',state)
    state = apply('0025_dependent_icmp',state)
    row = state.apps.get_model(app,'ZabbixInventorySyncSettings').objects.get()
    assert not any((row.sync_dependent_icmp,row.sync_existing_icmp,row.icmp_groups,row.icmp_templates,row.icmp_types))
    settings_row = state.apps.get_model(app,'ZabbixInventorySyncSettings').objects.get()
    assert (settings_row.snapshot_max_age_minutes,settings_row.mac_max_skew_minutes)==(30,5)
    Model = state.apps.get_model(app,'LogicalConnection')
    Link = state.apps.get_model(app,'ZabbixDeviceLink')
    assert 'virtual_connections' not in [field.name for field in Link._meta.fields]
    if '--fresh' in sys.argv:
        assert not Model.objects.exists()
    else:
        item = Model.objects.get()
        assert (item.interface_a_id,item.interface_b_id,item.prefix,item.status,item.owner.device_id) == (1,2,'192.0.2.0/30','active',2)
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor,Model._meta.db_table)
        indexed = {tuple(c['columns']) for c in constraints.values() if c['index'] or c['unique']}
        assert {('interface_a_id',),('interface_b_id',),('status','source'),('vrf_id','prefix'),('interface_a_id','interface_b_id')} <= indexed
    print('Migration check passed',sys.argv[1:])
