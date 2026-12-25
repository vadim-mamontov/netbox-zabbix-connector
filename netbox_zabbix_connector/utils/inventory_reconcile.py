"""Identity tracking and conservative garbage collection of imported components."""
from django.apps import apps
import logging


class Reconciler:
    def __init__(self, link, log=None, source=None):
        self.source = source or "legacy"
        self.log = log or logging.getLogger(__name__)
        self.old = link.inventory_objects or {}
        self.seen = {}

    def remember(self, obj, key):
        self.log.debug('Synchronized %s id=%s identity=%s', obj._meta.label_lower, obj.pk, key)
        sources = set(self.old.get(key, {}).get('sources', []))
        sources.add(self.source)
        self.seen[key] = {'model': obj._meta.label_lower, 'pk': obj.pk, 'sources': sorted(sources)}
        return obj

    def get(self, cls, key, **lookup):
        previous = self.old.get(key)
        obj = None
        if previous and previous['model'] == cls._meta.label_lower:
            obj = cls.objects.filter(pk=previous['pk'], device=lookup['device']).first()
        if obj is None:
            obj = cls.objects.filter(**lookup).first()
        if obj is None:
            obj = cls(**lookup)
        return obj

    def finish(self, link, allow_delete):
        updated = {**self.old, **self.seen}
        if allow_delete:
            priority = {'dcim.cable': 0, 'ipam.ipaddress': 1, 'dcim.macaddress': 1, 'dcim.interface': 2, 'dcim.module': 3, 'dcim.modulebay': 5}
            for key, entry in sorted(self.old.items(), key=lambda pair: priority.get(pair[1]['model'], 4)):
                if key in self.seen or entry['model'] == 'dcim.cable':
                    continue
                sources = set(entry.get('sources', ['legacy']))
                if self.source not in sources:
                    continue
                sources.discard(self.source)
                if sources:
                    updated[key] = {**entry, 'sources': sorted(sources)}
                    continue
                if key.startswith('lag-member:'):
                    apps.get_model('dcim.interface').objects.filter(pk=entry['pk'], device_id=link.device_id, lag_id=entry.get('lag')).update(lag=None)
                else:
                    retained = any(k != key and not k.startswith('lag-member:') and v['model'] == entry['model'] and v['pk'] == entry['pk'] for k,v in updated.items())
                    cls = apps.get_model(entry['model'])
                    obj = cls.objects.filter(pk=entry['pk']).first()
                    if obj is not None and not retained:
                        if hasattr(obj, 'device_id') and obj.device_id != link.device_id:
                            continue
                        if entry['model'] == 'ipam.ipaddress' and getattr(obj.assigned_object, 'device_id', None) != link.device_id:
                            # A duplicate address moved elsewhere must never be deleted.
                            updated.pop(key, None)
                            continue
                        if entry['model'] == 'dcim.interface' and (obj.cable_id or getattr(obj,'tunnel_termination',None)
                                or obj.zbx_virtual_a.filter(source='manual_lag',status='active').exists()
                                or obj.zbx_virtual_b.filter(source='manual_lag',status='active').exists()):
                            self.log.warning('Preserving connected interface %s', obj)
                            continue
                        self.log.info('Removing stale %s id=%s identity=%s from table %s', entry['model'], entry['pk'], key, self.source)
                        obj.delete()
                updated.pop(key, None)
        link.inventory_objects = updated
        link.save(update_fields=['inventory_objects'])
