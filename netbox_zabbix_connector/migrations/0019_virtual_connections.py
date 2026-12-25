from django.db import migrations, models


def preserve_connections(apps, schema_editor):
    Link = apps.get_model('netbox_zabbix_connector', 'ZabbixDeviceLink')
    Old = apps.get_model('netbox_zabbix_connector', 'ZabbixLogicalLink')
    alias = schema_editor.connection.alias
    links = {link.device_id: link for link in Link.objects.using(alias).filter(parent_id=None)}
    for row in Old.objects.using(alias).select_related('interface_a', 'interface_b').iterator():
        link = links.get(row.interface_a.device_id) or links.get(row.interface_b.device_id)
        if link:
            link.virtual_connections.append([row.interface_a_id, row.interface_b_id,
                                             row.address_a_id, row.address_b_id, row.network])
    for link in links.values():
        if link.virtual_connections:
            link.save(using=alias, update_fields=['virtual_connections'])


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0018_logical_links')]
    operations = [
        migrations.AddField(model_name='zabbixdevicelink', name='virtual_connections',
                            field=models.JSONField(default=list, blank=True, editable=False)),
        migrations.RunPython(preserve_connections, migrations.RunPython.noop),
        migrations.DeleteModel(name='ZabbixLogicalLink'),
    ]
