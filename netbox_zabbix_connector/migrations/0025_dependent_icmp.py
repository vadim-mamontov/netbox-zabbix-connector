from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0024_inventory_freshness')]
    operations = [
        migrations.AddField('zabbixinventorysyncsettings', 'sync_dependent_icmp', models.BooleanField(default=False)),
        migrations.AddField('zabbixinventorysyncsettings', 'sync_existing_icmp', models.BooleanField(default=False)),
        migrations.AddField('zabbixinventorysyncsettings', 'icmp_groups', models.JSONField(default=list, blank=True)),
        migrations.AddField('zabbixinventorysyncsettings', 'icmp_templates', models.JSONField(default=list, blank=True)),
        migrations.AddField('zabbixinventorysyncsettings', 'icmp_types', models.JSONField(default=list, blank=True)),
    ]
