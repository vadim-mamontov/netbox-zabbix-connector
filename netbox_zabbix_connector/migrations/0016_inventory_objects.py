from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0015_zabbixinventorysyncsettings')]
    operations = [migrations.AddField(model_name='zabbixdevicelink', name='inventory_objects', field=models.JSONField(blank=True, default=dict))]
