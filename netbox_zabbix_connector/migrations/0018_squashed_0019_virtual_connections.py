"""Skip the temporary 0.1.33 logical link table on clean installations."""
from django.db import migrations, models


class Migration(migrations.Migration):
    replaces = [
        ('netbox_zabbix_connector', '0018_logical_links'),
        ('netbox_zabbix_connector', '0019_virtual_connections'),
    ]
    dependencies = [('netbox_zabbix_connector', '0017_import_defaults')]
    operations = [
        migrations.AddField(model_name='zabbixdevicelink', name='virtual_connections',
                            field=models.JSONField(default=list, blank=True, editable=False)),
    ]
