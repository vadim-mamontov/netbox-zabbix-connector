from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0014_zabbixserver_internal_url_hosts')]
    operations = [
        migrations.CreateModel(
            name='ZabbixInventorySyncSettings',
            fields=[
                ('id', models.PositiveSmallIntegerField(default=1, editable=False, primary_key=True, serialize=False)),
                ('enabled', models.BooleanField(default=True)),
                ('interval_minutes', models.PositiveIntegerField(default=60)),
                ('last_run', models.DateTimeField(blank=True, null=True)),
            ],
            options={'verbose_name': 'Zabbix inventory sync settings'},
        ),
    ]
