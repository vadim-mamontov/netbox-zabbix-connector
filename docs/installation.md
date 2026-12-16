# Installation and testing

[Русский](ru/installation.md) · [Українська](uk/installation.md)

This is a testing build of NetBox Zabbix Connector 0.1.19. Install the supplied wheel or source archive; it is not published to PyPI. Supported NetBox range is 4.7.x. The sample deployment uses NetBox 4.7.6 and Zabbix 7.0.32. Use NetBox's supported Python version. PostgreSQL, Redis and a running NetBox worker are required.

Back up the target database and configuration before installation. Preserve existing plugins and their configuration when adding the entries below.

## Shared configuration

Add 
etbox_zabbix_connector` to `PLUGINS`, and add this entry to `PLUGINS_CONFIG`:

```python
PLUGINS = [
    # existing plugins ...
    'netbox_zabbix_connector',
]
PLUGINS_CONFIG = {
    # existing plugin settings ...
    'netbox_zabbix_connector': {
        'inventory_scheduler_interval_minutes': 1,
        'backgroundsync': {
            'objects': {'enabled': False, 'interval': 60},
            'templates': {'enabled': True, 'interval': 1440},
            'proxies': {'enabled': False, 'interval': 1440},
            'maintenance': {'enabled': False, 'interval': 15},
        },
        'trigger_dependencies': {'enabled': False},
    },
}
```

This testing configuration disables the inherited outbound host sync. Linked-device inventory uses its own job. Configure its run interval and enabled flag under **Zabbix Connector → Inventory Sync Settings**. Default: enabled, every 60 minutes. The configuration parameter controls scheduler checks, not the inventory run interval. Restart web and worker services after changing Python configuration.

## NetBox Docker

Run from your existing netbox-docker Compose directory. Copy the supplied wheel into a new `plugins` directory. Keep your existing NetBox image tag and all existing plugin install steps. Both web and worker must use the same custom image.

Create `Dockerfile-Connector` (replace the base image tag with your current exact 4.7.x tag):

```dockerfile
FROM netboxcommunity/netbox:v4.7.6-5.1.2
COPY plugins/netbox_zabbix_connector-0.1.19-py3-none-any.whl /tmp/
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /tmp/netbox_zabbix_connector-0.1.19-py3-none-any.whl
```

Merge into your Compose override; preserve existing settings, mounts, ports and other plugins:

```yaml
services:
  netbox:
    image: netbox-with-zabbix-connector:0.1.19
    build:
      context: .
      dockerfile: Dockerfile-Connector
  netbox-worker:
    image: netbox-with-zabbix-connector:0.1.19
    build:
      context: .
      dockerfile: Dockerfile-Connector
```

Add the shared configuration to `configuration/plugins.py` (the usual netbox-docker mounted configuration directory). Build, migrate and restart:

```bash
docker compose build netbox netbox-worker
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py check
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py migrate
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py collectstatic --no-input
docker compose up -d --no-deps netbox netbox-worker
docker compose logs --tail=100 netbox netbox-worker
```

If a separate proxy serves static files, retain the shared static volume and refresh its files. Some deployments collect static files at image build time instead; follow your existing image's convention. Install the plugin in any additional NetBox worker/scheduler images too. Installation into a running container alone is not persistent.

## Debian with an existing NetBox virtual environment

Examples assume NetBox at `/opt/netbox`, venv at `/opt/netbox/venv`, and systemd services 
etbox` and 
etbox-rq`. Adjust paths and names to the existing installation. Copy the wheel to `/opt/netbox/plugins/` and make it readable by the NetBox service user.

```bash
sudo /opt/netbox/venv/bin/python -m pip install /opt/netbox/plugins/netbox_zabbix_connector-0.1.19-py3-none-any.whl
```

If the venv uses uv instead of pip, use:

```bash
sudo uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/plugins/netbox_zabbix_connector-0.1.19-py3-none-any.whl
```

Add the shared configuration to `/opt/netbox/netbox/netbox/configuration.py`. Add the wheel's persistent absolute path to `/opt/netbox/local_requirements.txt` so NetBox upgrades reinstall the same plugin. Keep the wheel at that location.

```bash
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py check
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py migrate
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
sudo systemctl restart netbox netbox-rq
sudo systemctl status netbox netbox-rq --no-pager
sudo journalctl -u netbox-rq -n 100 --no-pager
```

## Zabbix setup and first test

1. Create a Zabbix API user/token with read access to monitored hosts, inventory and items. Linking/creating/deleting hosts or tagging dependents also needs write access to those host groups and relevant API methods. Do not store tokens in the release files.
2. Add the API endpoint and token under **Zabbix Connector → Servers**. Use an address reachable from the NetBox web and worker containers, such as `https://zabbix.example/api_jsonrpc.php`. `localhost` in a container means that container.
3. Import `zabbix_templates/combined-snmp-inventory-zabbix-7.0-v2.yaml` into Zabbix 7.0. Link the relevant standard/Cisco templates plus the extended hardware and LAG templates to a test host. Configure SNMP credentials/context and permit its MIB tables. Wait for the JSON items to contain current data.
4. Enable Automatic host inventory in Zabbix and populate vendor/model and serial fields through suitable items or manually. Link one test NetBox device using its **Zabbix Connector** tab.
5. Set the inventory run interval to 1 minute temporarily. Confirm the worker and the **Zabbix Sync Linked Device Inventory** job run. Allow the scheduler check interval plus queue time.
6. Check that the device name stays intact; inspect device type/manufacturer, serial, interfaces, IPs, MACs, hardware, console/power candidates and LAG members. Run twice to check repeat imports reuse objects.
7. Inspect candidate connector descriptions: the template marks these as requiring physical verification. FRU modules/PSUs with vendor and model become installed Modules; fixed or unidentified hardware becomes Inventory Items. Only attached or unambiguous stack-inferred LAG membership is applied. Missing/unknown snapshot rows do not delete existing components.
8. Confirm bulk Sync to/from Zabbix and dependent ICMP links on a test device, then restore the desired inventory interval.

## Upgrade, troubleshooting and removal

Keep all web/worker instances on the same wheel version. For upgrades, replace the wheel, rebuild Docker images or reinstall in the venv, run migrations and collectstatic, then restart all services. A normal plugin removal does not undo inventory changes already imported into NetBox. Disable inventory sync before removal; remove configuration only after stopping workers, then uninstall/rebuild. Restore a database backup if a full rollback is required.

If the menu is absent, check the installed package and PLUGINS entry. If a job never runs, inspect worker/scheduler logs and queues. If fields are absent, check host permissions and Latest data for the matching JSON item; empty SNMP visibility does not imply absent hardware. The combined template supplies connector evidence rather than a guaranteed physical port count. Learned forwarding MACs can represent downstream topology; review any imported cables against the physical network.

References: [NetBox plugin installation](https://netbox.readthedocs.io/en/stable/plugins/installation/) and [netbox-docker plugins](https://github.com/netbox-community/netbox-docker/wiki/Using-Netbox-Plugins).

Inventory reconciliation tracks imported object identities per device link. Matching existing objects are adopted and updated. Stale tracked objects are removed only on an available enabled host with successful fresh schema-valid snapshots and complete observed coverage across interface, IPv4, hardware, connector and LAG collections. Failed, missing, stale or uncertain data suppresses deletion. Untouched manual components and shared manufacturers/types are not garbage-collected. The first successful import establishes tracking for installations upgraded from earlier builds.

