"""Map interface inventory values into NetBox fields without inventing missing data."""
from decimal import Decimal
from django.db import transaction
from ipam.models import VLAN
from dcim.models import Interface


def apply_interface_fields(iface, data, log):
    values = {}
    description = data.get('alias') or data.get('if_alias') or data.get('description') or data.get('if_description')
    if description:
        values['description'] = str(description)[:200]
    for name in ('label', 'mtu', 'duplex', 'enabled', 'mgmt_only', 'wwn', 'mode', 'poe_mode', 'poe_type', 'tx_power', 'rf_role', 'rf_channel', 'rf_channel_frequency', 'rf_channel_width'):
        if data.get(name) is not None and data.get(name) != '':
            values[name] = data[name]
    if 'enabled' not in values and data.get('admin_status') in (1, 2, '1', '2'):
        values['enabled'] = str(data['admin_status']) == '1'
    # NetBox interface speed is in kbps. SNMP ifSpeed is bps; ifHighSpeed is Mbps.
    for key, multiplier in [('speed_kbps', 1), ('speed_mbps', 1000), ('speed_bps', Decimal('0.001')), ('speed', 1)]:
        if data.get(key) not in (None, ''):
            try:
                speed = int(Decimal(str(data[key])) * multiplier)
                if speed > 0:
                    values['speed'] = speed
                    break
            except Exception:
                log.warning('Invalid %s for interface %s: %s', key, iface, data[key])
    changed = []
    for name, value in values.items():
        try:
            field = iface._meta.get_field(name)
            if field.is_relation or field.many_to_many:
                continue
            cleaned = field.clean(value, iface)
            if getattr(iface, name) != cleaned:
                setattr(iface, name, cleaned)
                changed.append(name)
        except Exception as exc:
            log.warning('Skipping invalid interface field %s on %s: %s', name, iface, exc)
    if changed:
        iface.save()
        log.info('Interface %s updated fields: %s', iface, ', '.join(changed))


def apply_interface_relations(device, iface, data, log):
    # Only explicit relationships are used. No parent, bridge or VLAN is guessed.
    for field, key in [('parent', 'parent_interface'), ('bridge', 'bridge_interface')]:
        if data.get(key):
            target = Interface.objects.filter(device=device, name=data[key]).first()
            if target and target.pk != iface.pk:
                try:
                    with transaction.atomic():
                        setattr(iface, field, target)
                        iface.full_clean()
                        iface.save()
                except Exception as exc:
                    iface.refresh_from_db()
                    log.warning('Cannot apply interface %s relationship on %s: %s', field, iface, exc)
    def vlan(vid):
        choices = VLAN.objects.filter(vid=int(vid))
        local = choices.filter(site=device.site)
        if local.count() == 1:
            return local.first()
        global_choices = choices.filter(site__isnull=True)
        return global_choices.first() if not local.exists() and global_choices.count() == 1 else None
    if data.get('untagged_vlan') not in (None, ''):
        try:
            obj = vlan(data['untagged_vlan'])
            if obj:
                iface.untagged_vlan = obj
                iface.save()
            else:
                log.warning('No unique VLAN %s for %s; assignment skipped.', data['untagged_vlan'], iface)
        except (ValueError, TypeError) as exc:
            log.warning('Invalid untagged VLAN for %s: %s', iface, exc)
    if isinstance(data.get('tagged_vlans'), list):
        try:
            objects = [vlan(vid) for vid in data['tagged_vlans']]
            if all(objects):
                iface.tagged_vlans.set(objects)
            else:
                log.warning('Tagged VLANs for %s are missing/ambiguous; assignment preserved.', iface)
        except (ValueError, TypeError) as exc:
            log.warning('Invalid tagged VLANs for %s: %s', iface, exc)
