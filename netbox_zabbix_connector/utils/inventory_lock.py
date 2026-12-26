"""Session advisory locks automatically release when a worker connection dies."""
from contextlib import contextmanager
import hashlib
from django.db import connection


def device_inventory_lock(device_id):
    return advisory_lock(f'netbox-zabbix-device:{device_id}')


@contextmanager
def advisory_lock(resource):
    key=int.from_bytes(hashlib.sha256(resource.encode()).digest()[:8], 'big', signed=True)
    with connection.cursor() as cursor:
        cursor.execute('SELECT pg_try_advisory_lock(%s)', [key])
        acquired=cursor.fetchone()[0]
    try:
        yield acquired
    finally:
        if acquired:
            with connection.cursor() as cursor:
                cursor.execute('SELECT pg_advisory_unlock(%s)', [key])
