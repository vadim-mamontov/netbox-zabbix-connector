from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0023_manual_lag')]
    operations = [
        migrations.AddField('zabbixinventorysyncsettings', 'snapshot_max_age_minutes',
                            models.PositiveIntegerField(default=30)),
        migrations.AddField('zabbixinventorysyncsettings', 'mac_max_skew_minutes',
                            models.PositiveIntegerField(default=5)),
    ]
