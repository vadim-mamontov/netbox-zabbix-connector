from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0022_topology')]
    operations = [
        migrations.AlterField('logicalconnection', 'owner', models.ForeignKey(
            'netbox_zabbix_connector.ZabbixDeviceLink', null=True, on_delete=models.CASCADE, related_name='+')),
    ]
