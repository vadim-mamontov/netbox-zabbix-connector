from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [('netbox_zabbix_connector', '0016_inventory_objects')]
    operations = [
        migrations.AddField(model_name='zabbixinventorysyncsettings', name=name,
            field=models.ForeignKey(to=target, on_delete=django.db.models.deletion.SET_NULL, null=True, blank=True, related_name='+'))
        for name, target in [('default_site', 'dcim.site'), ('default_device_type', 'dcim.devicetype'), ('default_role', 'dcim.devicerole')]
    ]
