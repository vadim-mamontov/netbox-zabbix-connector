import django.db.models.deletion
import taggit.managers
import utilities.json
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('dcim', '0001_initial'),
        ('netbox_zabbix_connector', '0012_zabbixserver_skip_version_check'),
    ]

    operations = [
        migrations.CreateModel(
            name='ZabbixDeviceLink',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('created', models.DateTimeField(auto_now_add=True, null=True)),
                ('last_updated', models.DateTimeField(auto_now=True, null=True)),
                ('custom_field_data', models.JSONField(blank=True, default=dict, encoder=utilities.json.CustomFieldJSONEncoder)),
                ('hostid', models.CharField(max_length=32)),
                ('host', models.CharField(max_length=255)),
                ('name', models.CharField(blank=True, max_length=255)),
                ('is_icmp', models.BooleanField(default=False)),
                ('tags', taggit.managers.TaggableManager(through='extras.TaggedItem', to='extras.Tag')),
                ('device', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='zabbix_links', to='dcim.device')),
                ('parent', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name='dependent_hosts', to='netbox_zabbix_connector.zabbixdevicelink')),
                ('zabbixserver', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='device_links', to='netbox_zabbix_connector.zabbixserver')),
            ],
            options={'ordering': ('device__name', 'parent_id', 'host')},
        ),
        migrations.AddConstraint(
            model_name='zabbixdevicelink',
            constraint=models.UniqueConstraint(fields=('zabbixserver', 'hostid'), name='zbx_device_link_unique_remote_host'),
        ),
        migrations.AddConstraint(
            model_name='zabbixdevicelink',
            constraint=models.UniqueConstraint(condition=models.Q(('parent__isnull', True)), fields=('device',), name='zbx_device_link_one_main_host'),
        ),
    ]
