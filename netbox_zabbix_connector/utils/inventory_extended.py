"""Import the optional v2 ENTITY-MIB, connector and LAG snapshots."""
from dcim.models import ConsolePort, InventoryItem, Manufacturer, Module, ModuleBay, ModuleType, PowerOutlet, PowerPort, Interface
from django.utils.text import slugify


def sync_extended(device, snapshots, reconcile=None):
    counts = {'modules': 0, 'console_ports': 0, 'power_ports': 0, 'lag_members': 0}
    hardware = snapshots.get('std.snmp.inventory.hardware.json', {})
    for row in hardware.get('rows', []):
        kind = row.get('entity_class')
        if kind not in ('module', 'power_supply', 'fan', 'cpu', 'battery'):
            continue
        index = row.get('entity_index')
        name = str(row.get('name') or f'{kind}-{index}')[:64]
        vendor, model = row.get('manufacturer'), row.get('model')
        description = str(row.get('description') or '')[:200]
        # Only reported replaceable modules with a model become installed Modules.
        if kind in ('module', 'power_supply') and row.get('is_fru') is True and vendor and model:
            manufacturer = Manufacturer.objects.filter(name__iexact=vendor).first()
            if manufacturer is None:
                manufacturer, _ = Manufacturer.objects.get_or_create(name=vendor, defaults={'slug':slugify(vendor)[:100]})
            module_type, _ = ModuleType.objects.get_or_create(manufacturer=manufacturer, model=model)
            bay, _ = ModuleBay.objects.get_or_create(device=device, name=f'Zabbix entity {index}', defaults={'description': description})
            module = Module.objects.filter(device=device, module_bay=bay).first()
            if module is None:
                module = Module(device=device, module_bay=bay, module_type=module_type, status='active')
            module.module_type = module_type
            if row.get('serial'):
                module.serial = str(row['serial'])[:50]
            module.save()
            if reconcile:
                reconcile.remember(module, f'module:{index}')
                reconcile.remember(bay, f'bay:{index}')
            counts['modules'] += 1
        else:
            # Fixed or unidentified hardware remains inventory, rather than an invented module bay.
            item_name = f'{name} [entity {index}]'[:64]
            item = reconcile.get(InventoryItem, f'hardware:{index}', device=device, name=item_name) if reconcile else InventoryItem.objects.get_or_create(device=device, name=item_name)[0]
            item.name = item_name
            item.description = description
            if row.get('serial'):
                item.serial = str(row['serial'])[:50]
            if model:
                item.part_id = str(model)[:50]
            item.save()
            if reconcile:
                reconcile.remember(item, f'hardware:{index}')

    connectors = snapshots.get('std.snmp.inventory.connectors.json', {})
    mapping = {'console_candidate': (ConsolePort, 'console_ports'), 'power_input_candidate': (PowerPort, 'power_ports'), 'power_outlet_candidate': (PowerOutlet, 'power_ports')}
    for row in connectors.get('rows', []):
        if row.get('kind') not in mapping:
            continue
        cls, counter = mapping[row['kind']]
        index = row.get('entity_index') or '-'.join(map(str, row.get('if_indexes', [])))
        name = str(row.get('name') or row.get('interface') or f'Zabbix connector {index}')[:64]
        key = f'connector:{row["kind"]}:{index or name}'
        obj = reconcile.get(cls, key, device=device, name=name) if reconcile else cls.objects.get_or_create(device=device, name=name)[0]
        obj.name = name
        obj.description = ('Zabbix candidate; physical verification required. ' + str(row.get('description') or row.get('evidence') or ''))[:200]
        obj.save()
        if reconcile:
            reconcile.remember(obj, key)
        counts[counter] += 1

    lag = snapshots.get('std.snmp.inventory.lag.json', {})
    def interface(name, index, aggregate=False):
        name = str(name or f'if-{index}')[:64]
        obj = reconcile.get(Interface, f'interface:{index or name}', device=device, name=name) if reconcile else Interface.objects.get_or_create(device=device, name=name, defaults={'type': 'lag' if aggregate else 'other'})[0]
        obj.name = name
        if not obj.pk:
            obj.type = 'lag' if aggregate else 'other'
        obj.save()
        if aggregate and obj.type != 'lag':
            obj.type = 'lag'
            obj.save()
        if reconcile:
            reconcile.remember(obj, f'interface:{index or name}')
        return obj
    for row in lag.get('aggregators', []):
        interface(row.get('interface'), row.get('if_index'), True)
    for row in lag.get('rows', []):
        if row.get('conflicting_stack') or row.get('status') not in ('attached', 'stack_inferred') or not row.get('aggregate_if_index'):
            continue
        aggregate = interface(row.get('aggregate_interface'), row['aggregate_if_index'], True)
        member = interface(row.get('member_interface'), row.get('member_if_index'))
        if member.pk != aggregate.pk and member.type != 'lag':
            member.lag = aggregate
            member.full_clean()
            member.save()
            if reconcile:
                reconcile.seen[f'lag-member:{member.pk}'] = {'model': 'dcim.interface', 'pk': member.pk, 'lag': aggregate.pk, 'sources': [reconcile.source]}
            counts['lag_members'] += 1
    return counts
