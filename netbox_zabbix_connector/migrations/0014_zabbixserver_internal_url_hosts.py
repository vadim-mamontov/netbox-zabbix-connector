import netbox_zabbix_connector.validators.validate_zabbix_url
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('netbox_zabbix_connector', '0013_zabbixdevicelink'),
    ]

    operations = [
        migrations.AlterField(
            model_name='zabbixserver',
            name='url',
            field=models.CharField(max_length=200, validators=[netbox_zabbix_connector.validators.validate_zabbix_url.validate_zabbix_url]),
        ),
    ]
