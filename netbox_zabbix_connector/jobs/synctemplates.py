import datetime

from django.utils.timezone import make_aware

from netbox_zabbix_connector.models import ZabbixTemplate
from netbox_zabbix_connector.choices import HostInterfaceRequirementChoices
from netbox_zabbix_connector.constants import ITEM_TYPE_TO_INTERFACE_REQUIREMENT
from netbox_zabbix_connector.utils import ZabbixConnection
from netbox_zabbix_connector.utils.helpers import create_or_update_zabbixmacro, create_or_update_zabbixtemplate

__all__ = ('SyncTemplatesJob',)


class SyncTemplatesJob:
    def __init__(self, **kwargs):
        self.instance = kwargs.get('instance')
        self.force = kwargs.get('force', False)
        self.log = kwargs.get('log')

    def run(self):
        if not self.force and not self.instance.sync_enabled:
            return

        try:
            with ZabbixConnection(self.instance) as api:
                templates = api.template.get(output='extend', selectMacros='extend')

                for template in templates:
                    zabbixtemplate = create_or_update_zabbixtemplate(template=template, zabbixserver=self.instance)
                    interface_requirements = set()

                    if not zabbixtemplate:
                        # print(f"Template {template['name']} wasn't found!")
                        # No template found and not created, something went wrong...
                        continue

                    if self.log:
                        self.log.info(f"Imported template {template['templateid']}: {template['name']}")
                    for macro in template.get('macros', []):
                        create_or_update_zabbixmacro(macro=macro, zabbixtemplate=zabbixtemplate)

                    # Get all items on the template
                    items_on_template = api.item.get(output='extend', templateids=template['templateid'], inherited=False)
                    # Get all discovery rules on the template
                    prototypes = api.itemprototype.get(output=['type'], templateids=[template['templateid']])
                    items_on_template.extend(prototypes)

                    for item in items_on_template:
                        item_type = int(item.get('type', -1))
                        requirements = ITEM_TYPE_TO_INTERFACE_REQUIREMENT.get(item_type, [HostInterfaceRequirementChoices.NONE])
                        interface_requirements.update(requirements)

                    final_requirements = []
                    # Normalize the interface requirements
                    if HostInterfaceRequirementChoices.ANY in interface_requirements:
                        final_requirements = [HostInterfaceRequirementChoices.ANY]
                    elif HostInterfaceRequirementChoices.NONE in interface_requirements and len(interface_requirements) == 1:
                        final_requirements = [HostInterfaceRequirementChoices.NONE]
                    else:
                        for requirement in interface_requirements:
                            if requirement == HostInterfaceRequirementChoices.NONE:
                                continue
                            final_requirements.append(requirement)

                    # Update the template object if needed
                    if set(zabbixtemplate.interface_requirements) != set(final_requirements):
                        zabbixtemplate.interface_requirements = final_requirements
                        zabbixtemplate.save()

            self.instance.last_sync_state = True
            self.instance.last_sync = make_aware(datetime.datetime.now())
            self.instance.last_sync_message = f'Success: imported/updated {len(templates)} templates'
            if self.log:
                self.log.info(self.instance.last_sync_message)
            self.instance.save()

        except ConnectionError as e:
            self.instance.last_sync_state = False
            self.instance.last_sync = make_aware(datetime.datetime.now())
            self.instance.last_sync_message = f'Login error: {e}'
            self.instance.save()
            raise ConnectionError(f'Login error: {e}')
        except Exception as e:
            self.instance.last_sync_state = False
            self.instance.last_sync = make_aware(datetime.datetime.now())
            self.instance.last_sync_message = f'Unexpected error: {e}'
            self.instance.save()
            raise RuntimeError(f'Unexpected error: {e}')
