from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0021_remove_virtual_connections_json')]
    operations = [
        migrations.AddField('zabbixinventorysyncsettings', 'log_level', models.CharField(
            max_length=10, default='info', choices=[('debug','Debug'),('info','Info'),('warning','Warning'),('error','Error')])),
        migrations.AddField('zabbixinventorysyncsettings', 'topology_state', models.JSONField(default=dict, editable=False)),
        *[migrations.AlterField('logicalconnection', name, models.ForeignKey(
            'ipam.IPAddress', null=True, on_delete=models.CASCADE, related_name='+')) for name in ('address_a','address_b')],
    ]
