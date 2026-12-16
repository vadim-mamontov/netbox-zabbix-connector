from uuid import uuid4
from django.db import transaction
from django.contrib.auth import get_user_model
from dcim.models import DeviceRole,DeviceType,Manufacturer,Site
from netbox_zabbix_connector.models import ZabbixInventorySyncSettings
from netbox_zabbix_connector.forms.bulksync import FromZabbixForm
from netbox_zabbix_connector.forms.inventory_sync import InventorySyncSettingsForm
from netbox_zabbix_connector.utils.import_defaults import suggest_defaults
from netbox_zabbix_connector.utils.bulk_matching import polling_type
with transaction.atomic():
 prefix='import-default-check-'+uuid4().hex[:7]
 user=get_user_model().objects.filter(is_superuser=True).first()
 vendor=Manufacturer.objects.create(name=prefix,slug=prefix)
 model=DeviceType.objects.create(manufacturer=vendor,model=prefix,slug=prefix)
 role=DeviceRole.objects.create(name=prefix,slug=prefix)
 site=Site.objects.first()
 settings=ZabbixInventorySyncSettings.load();settings.default_site=site;settings.default_device_type=model;settings.default_role=role;settings.save()
 form=FromZabbixForm(devices=[],parents=[],user=user)
 host={'inventory':{'hardware':prefix,'vendor':prefix},'tags':[{'tag':'netbox_role','value':prefix}],'parentTemplates':[],'hostgroups':[]}
 values,reasons=suggest_defaults(host,form,settings)
 assert values=={'device_type':model.pk,'role':role.pk,'site':site.pk}
 values,reasons=suggest_defaults({'inventory':{}},form,settings)
 assert values=={'site':site.pk,'device_type':model.pk,'role':role.pk}
 settings_form=InventorySyncSettingsForm({'enabled':'on','interval_minutes':60,'default_site':site.pk,'default_device_type':model.pk,'default_role':role.pk},instance=settings,user=user)
 assert settings_form.is_valid(),settings_form.errors
 settings_form.save()
 assert polling_type({'_polling_types':['ICMP','SNMP']})=='ICMP, SNMP'
 assert polling_type({'interfaces':[{'type':'2'}]})=='SNMP'
 assert polling_type({'_polling_types':['Agent (active)']})=='Agent (active)'
 assert polling_type({'_ping_only':True})=='ICMP'
 print('PASS unique model/vendor match, explicit role match, configured defaults, settings form validation, ICMP/SNMP/Agent and mixed polling labels')
 transaction.set_rollback(True)
