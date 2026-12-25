from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('netbox_zabbix_connector', '0017_import_defaults'),
        ('dcim', '0001_initial'),
        ('ipam', '0001_initial'),
    ]
    operations = [
        migrations.CreateModel(
            name='ZabbixLogicalLink',
            fields=[
                ('id', models.BigAutoField(primary_key=True, serialize=False, auto_created=True, verbose_name='ID')),
                ('interface_a', models.ForeignKey('dcim.Interface', on_delete=models.CASCADE, related_name='+')),
                ('interface_b', models.ForeignKey('dcim.Interface', on_delete=models.CASCADE, related_name='+')),
                ('address_a', models.ForeignKey('ipam.IPAddress', on_delete=models.CASCADE, related_name='+')),
                ('address_b', models.ForeignKey('ipam.IPAddress', on_delete=models.CASCADE, related_name='+')),
                ('network', models.CharField(max_length=18)),
            ],
            options={'constraints': [
                models.UniqueConstraint(fields=('interface_a', 'interface_b'), name='zbx_unique_logical_pair'),
                models.CheckConstraint(condition=models.Q(interface_a__lt=models.F('interface_b')), name='zbx_ordered_logical_pair'),
            ]},
        ),
    ]
