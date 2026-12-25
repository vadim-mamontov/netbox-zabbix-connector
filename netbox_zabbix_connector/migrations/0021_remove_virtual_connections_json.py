from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector','0020_logical_connection')]
    operations = [migrations.RemoveField(model_name='zabbixdevicelink', name='virtual_connections')]
