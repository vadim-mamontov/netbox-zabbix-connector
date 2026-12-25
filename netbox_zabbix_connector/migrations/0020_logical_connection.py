from django.db import migrations, models
from django.db.models import Q, F


def transfer(apps, editor):
    Link = apps.get_model('netbox_zabbix_connector', 'ZabbixDeviceLink')
    Connection = apps.get_model('netbox_zabbix_connector', 'LogicalConnection')
    Interface = apps.get_model('dcim', 'Interface')
    IP = apps.get_model('ipam', 'IPAddress')
    db = editor.connection.alias
    owners = Link.objects.using(db).filter(parent_id=None).exclude(virtual_connections=[])
    for owner in owners.iterator():
        entries = owner.virtual_connections
        ports = dict(Interface.objects.using(db).filter(pk__in={n for e in entries for n in e[:2]}).values_list('pk','device_id'))
        ips = dict(IP.objects.using(db).filter(pk__in={n for e in entries for n in e[2:4]}).values_list('pk','vrf_id'))
        for a,b,left,right,prefix in entries:
            if a not in ports or b not in ports or owner.device_id not in (ports[a],ports[b]):
                continue
            if left not in ips or right not in ips or ips[left] != ips[right] or a == b:
                continue
            if a > b:
                a,b,left,right = b,a,right,left
            Connection.objects.using(db).get_or_create(interface_a_id=a, interface_b_id=b, defaults={
                'address_a_id':left, 'address_b_id':right, 'owner_id':owner.pk, 'prefix':prefix, 'vrf_id':ips[left]})


def restore(apps, editor):
    Link = apps.get_model('netbox_zabbix_connector', 'ZabbixDeviceLink')
    Connection = apps.get_model('netbox_zabbix_connector', 'LogicalConnection')
    db = editor.connection.alias
    for link in Link.objects.using(db).filter(parent_id=None).iterator():
        rows = Connection.objects.using(db).filter(owner_id=link.pk, status='active')
        link.virtual_connections = list(rows.values_list('interface_a_id','interface_b_id','address_a_id','address_b_id','prefix'))
        link.save(using=db, update_fields=['virtual_connections'])


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector','0019_virtual_connections'), ('ipam','0001_initial'), ('dcim','0001_initial')]
    operations = [
        migrations.CreateModel(
            name='LogicalConnection',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name='ID')),
                ('owner', models.ForeignKey('netbox_zabbix_connector.ZabbixDeviceLink', on_delete=models.CASCADE, related_name='+')),
                ('interface_a', models.ForeignKey('dcim.Interface', on_delete=models.CASCADE, related_name='zbx_virtual_a')),
                ('interface_b', models.ForeignKey('dcim.Interface', on_delete=models.CASCADE, related_name='zbx_virtual_b')),
                ('address_a', models.ForeignKey('ipam.IPAddress', on_delete=models.CASCADE, related_name='+')),
                ('address_b', models.ForeignKey('ipam.IPAddress', on_delete=models.CASCADE, related_name='+')),
                ('vrf', models.ForeignKey('ipam.VRF', null=True, blank=True, on_delete=models.CASCADE, related_name='+')),
                ('prefix', models.CharField(max_length=64, db_index=True)),
                ('connection_type', models.CharField(max_length=24, default='virtual', db_index=True)),
                ('source', models.CharField(max_length=24, default='ipv4_30')),
                ('status', models.CharField(max_length=16, default='active', choices=[
                    ('active','Active'),('stale','Stale'),('disabled','Disabled')])),
                ('last_verified', models.DateTimeField(null=True, blank=True)),
            ],
            options={
                'constraints': [
                    models.UniqueConstraint(fields=('interface_a','interface_b'), name='zbx_logical_pair'),
                    models.CheckConstraint(condition=Q(interface_a__lt=F('interface_b')), name='zbx_logical_order'),
                ],
                'indexes': [
                    models.Index(fields=['status','source'],name='zbx_logic_state'),
                    models.Index(fields=['vrf','prefix'],name='zbx_logic_subnet'),
                ],
            },
        ),
        migrations.RunPython(transfer, restore),
    ]
