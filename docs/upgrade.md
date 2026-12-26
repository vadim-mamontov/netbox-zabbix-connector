# Upgrade to NetBox Zabbix Connector 0.1.50

[Русский](ru/upgrade.md) · [Українська](uk/upgrade.md)

This release targets NetBox 4.7.x. It includes stable inventory identity tracking and guarded removal of stale synchronized components. Upgrade all web, worker and scheduler instances together. Use the supplied wheel; this build is not published to PyPI.

See [release notes](../RELEASE.md) for ICMP setup and LACP checks. From 0.1.47, apply migration 0025_dependent_icmp and restart all workers. Both ICMP options start disabled.

## Before upgrading

1. Disable inventory sync in **Zabbix Connector → Inventory Sync Settings** and wait for active inventory jobs to finish. Stop workers before migrations so old code cannot process new jobs.
2. Back up the NetBox PostgreSQL database and configuration. Keep the previous wheel/image and record its version. A database restore is required to reliably undo migrations and imported/deleted inventory changes.
3. Extract this bundle. Verify `sha256sum -c SHA256SUMS` from the extracted directory. Dependency downloads require internet access or a prepared offline wheelhouse.
4. Keep the existing plugin configuration, Zabbix server tokens and links. The new tracking field is added by migration `0016_inventory_objects`; do not remove or reinstall the plugin database tables.

## Docker upgrade

Run commands from the existing netbox-docker Compose directory. Copy `netbox_zabbix_connector-0.1.50-py3-none-any.whl` into `plugins/`. Update your existing plugin Dockerfile to install that wheel, preserving the current NetBox base image and all other plugins:

```dockerfile
COPY plugins/netbox_zabbix_connector-0.1.50-py3-none-any.whl /tmp/
RUN /usr/local/bin/uv pip install --python /opt/netbox/venv/bin/python /tmp/netbox_zabbix_connector-0.1.50-py3-none-any.whl
```

Use the same new image for web and worker services; if you use the example image name from installation.md, change its tag to `netbox-with-zabbix-connector:0.1.50` in both services. Preserve your existing mounts and environment. Then:

```bash
docker compose build netbox netbox-worker
docker compose stop netbox-worker netbox
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py check
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py migrate
docker compose run --rm --no-deps --entrypoint /opt/netbox/venv/bin/python netbox /opt/netbox/netbox/manage.py collectstatic --no-input
docker compose up -d --no-deps netbox netbox-worker
docker compose exec netbox /opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
docker compose exec netbox-worker /opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
docker compose logs --tail=100 netbox netbox-worker
```

Both version commands must print `0.1.50`. Update any additional worker/scheduler services too. If static files are served by a separate proxy or collected during the image build, follow the existing deployment's static-file workflow as described in installation.md.

## Debian virtual environment upgrade

Adjust paths and service names if your installation differs. Copy the wheel to `/opt/netbox/plugins/` and keep it there for future NetBox upgrades.

```bash
sudo systemctl stop netbox-rq netbox
sudo /opt/netbox/venv/bin/python -m pip install --upgrade /opt/netbox/plugins/netbox_zabbix_connector-0.1.50-py3-none-any.whl
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py check
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py migrate
sudo -u netbox /opt/netbox/venv/bin/python /opt/netbox/netbox/manage.py collectstatic --no-input
sudo systemctl start netbox netbox-rq
/opt/netbox/venv/bin/python -c "from importlib.metadata import version; print(version('netbox-zabbix-connector'))"
sudo systemctl status netbox netbox-rq --no-pager
```

If pip is not installed in your venv, substitute `sudo uv pip install --python /opt/netbox/venv/bin/python /opt/netbox/plugins/netbox_zabbix_connector-0.1.50-py3-none-any.whl` for the pip command. Replace the old wheel path in `/opt/netbox/local_requirements.txt` with the new path; do not leave both versions listed.

## After upgrading

- Confirm migration `0025_dependent_icmp` is applied with `manage.py showmigrations netbox_zabbix_connector` using the same venv/container Python as above.
- Keep or import the supplied v2 Zabbix template and confirm linked hosts produce current JSON inventory. No template revision beyond v2 is required by this upgrade.
- Re-enable inventory sync and test on a small set of linked devices. Inspect job/worker logs. Run twice: the second run should reuse records, including renamed interfaces identified by ifIndex.
- Existing installations establish tracking as components are matched during successful imports. Only tracked synchronized objects are candidates for removal. Unrelated manual components and shared manufacturer/model definitions are retained.
- Removal requires a healthy available enabled host and successful fresh schema-valid snapshots with observed coverage across interface, IPv4, hardware, connector and LAG collections. Missing, stale, failed or uncertain collection suppresses deletion. Empty snapshots labelled as not proof of absence do not authorize removal.
- If you must roll back, disable synchronization and stop web/workers, restore the pre-upgrade database and previous configuration/image or wheel, then restart. Reinstalling an old wheel alone does not restore deleted objects.

For a new server, follow [installation.md](installation.md) instead.

## Inventory job logs

Open NetBox Jobs (under System), select **Zabbix Sync Linked Device Inventory**, and inspect its log. Each scheduler check states whether sync is disabled or not yet due. An actual run lists linked devices, host availability, snapshot row counts/coverage, absent or failed collections, synchronized object identifiers, deletion decisions and errors. The final summary reports successful and failed devices. Device work runs inside this NetBox job so results are retained in the job record rather than detached RQ jobs. Worker service/container logs also contain these messages. No API tokens or complete item payloads are logged.

Since 0.1.19, each populated healthy JSON table updates/removes its own tracked inventory independently. No full vendor template set is required. Missing, stale, failed or empty collections preserve their own records; other healthy collections continue. IP conflicts never reassign addresses and do not block other table actions. Shared ownership prevents one table from deleting an object still supplied by another. Legacy tracking is adopted as records are matched.

Interface details in 0.1.50: reimport the bundled combined SNMP template with updates to existing items enabled. It adds ifType, alias/description, MTU, speed and administrative state to the relevant IF-MIB snapshots. Existing monitored net.if.* items are also used. Reported speed is converted to NetBox kbps; admin status controls enabled, not operational link state. Unsupported or absent fields are preserved. Explicit VLAN assignments reuse unique existing VLANs rather than creating guessed VLANs.

## LACP member cables and neighbor discovery (0.1.50)

Reimport the bundled YAML and attach **Standard SNMP LLDP Neighbors** to the Cisco switch (and optionally the MikroTik routers). Ensure SNMP can read LLDP-MIB and LLDP is enabled on member ports. On RouterOS, inspect `/ip neighbor discovery-settings print` and `/ip neighbor print detail`; on Cisco, inspect `show lldp neighbors detail`. The JSON must report local and remote physical port identifiers and a remote system name matching a NetBox device or linked Zabbix host. Interfaces on both endpoints must be imported first; unresolved peers are retried on later inventory runs.

A bond/port-channel MAC in FDB does not prove which member goes to which physical peer. The importer skips logical aggregate endpoints and shared/ambiguous MACs and logs why. LLDP evidence with physical port names allows one cable per member and preserves LAG membership on those interfaces. Existing conflicting cables are not replaced. Transient FDB/LLDP disappearance does not delete physical cables.

MAC addresses now use NetBox 4.7 MACAddress records and primary-MAC relations. The next interface import repairs MACs previously assigned only to a temporary Python attribute.

In 0.1.50, run migrations through 0025_dependent_icmp. Configure default import site, device type and role on Inventory Sync Settings. Unique permitted existing model/vendor and role matches override configured type/role defaults. Unresolved fields without configured defaults stay blank for review. Nothing is created in the database merely by generating suggestions. Existing linked/matched devices retain their own values. Polling type shows observed enabled-item methods, including mixed methods; configured interfaces are a fallback.

## Parallel inventory workers

The existing scheduled **Zabbix Sync Linked Device Inventory** job now dispatches **Zabbix Device Inventory** jobs, one per linked device. Its log/data lists child job IDs and a dependent **Zabbix Inventory Connection Discovery** job. Device jobs run concurrently when multiple workers listen to the low queue. The connection job waits for every inventory job, including failed jobs, and processes only successful inventory snapshots. It runs serially so both endpoint inventories exist before matching cables. An active connection job prevents another periodic batch from being dispatched.

PostgreSQL session advisory locks prevent concurrent synchronization of the same device and release automatically if the worker connection dies. Different devices can proceed independently. Default device job timeout is 900 seconds, connection job timeout is 1800 seconds, and Zabbix API request timeout is 30 seconds. Change them under the existing plugin configuration entry:

```python
'inventory_device_timeout_seconds': 900,
'inventory_connections_timeout_seconds': 1800,
'inventory_api_timeout_seconds': 30,
```

The API timeout is applied by the shared Zabbix connection helper. Restart web and all workers after changing configuration. Progress is periodically saved to the native job log; individual table transactions can delay visibility until they commit. Job results include per-device counts and failures. No database migration is required beyond 0025.

### Docker: two workers

Use the same 0.1.50 custom image for all workers. From the Compose directory:

```bash
docker compose up -d --no-deps --scale netbox-worker=2 netbox-worker
docker compose ps
docker compose logs --tail=100 netbox-worker
```

The Compose worker service must not declare a fixed `container_name` or publish a conflicting host port. All replicas must share the same NetBox database, task Redis, configuration and installed plugin version. Keep workers listening on the normal high/default/low queues. Start with two workers and monitor Zabbix, PostgreSQL and memory before increasing to four. Preserve the desired worker count when redeploying.

### Debian venv with four additional workers

If the extra units already use the template netbox-rq@.service, include all instances when stopping and starting services in the upgrade steps above. After draining the queues, use these Bash commands at the corresponding steps.

```bash
sudo systemctl stop netbox-rq netbox-rq@{1..4} netbox
# Install the wheel, migrate and collect static files before starting services.
sudo systemctl start netbox netbox-rq netbox-rq@{1..4}
systemctl list-units --type=service 'netbox-rq*'
```

### Debian venv: second worker

Keep the existing `netbox-rq` service and add a separate systemd service using the same service user/group, environment and working directory as the existing one. Copy its unit to `/etc/systemd/system/netbox-rq-2.service`, then change its description and verify that its `ExecStart` runs the same venv and `manage.py rqworker high default low`. Use a distinct worker name if the original command specifies `--name`; otherwise RQ generates unique names. Then:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now netbox-rq-2
sudo systemctl status netbox-rq netbox-rq-2 --no-pager
```

Before upgrading an installation with an already-running old monolithic sync, disable inventory sync and allow it to finish or stop it deliberately before replacing workers. Do not merely mark a still-executing job as failed. Re-enable sync after all workers use the new version.

The inventory phase now sets primary IP from a literal main Zabbix polling endpoint after interface/IP import. SNMP is preferred over Agent/IPMI/JMX when several main endpoints exist. It reuses a matching on-device address; an otherwise unassigned/new polling IP is attached to a virtual management interface. Duplicate IPs assigned elsewhere are skipped. DNS-only targets and ambiguous multiple-VRF matches preserve the existing primary.

Per-device jobs appear in the global Jobs list with the device name in the title and IDs in job data. NetBox 4.7 does not allow native Job object assignment to Device; inventory changes still appear in the device Change Log.

## RouterOS bridge VLAN filtering and LACP ports (0.1.50)

The existing SNMP interface/ARP/FDB templates do not collect RouterOS bridge VLAN filtering membership. This release adds **MikroTik Bridge VLAN Inventory by HTTP**, an optional Zabbix Script item that reads `/rest/interface/bridge`, `/rest/interface/bridge/port` and `/rest/interface/bridge/vlan` using GET only. It requires RouterOS REST access over HTTPS reachable from the Zabbix server/proxy and a dedicated read-only account with the necessary REST access. The plugin receives only the resulting JSON through Zabbix; it does not need router credentials.

Import the updated YAML, attach the new template only to the MikroTik hosts that need it, and configure host macros `{$ROS.INVENTORY.URL}` (for example `https://router.example/rest`), `{$ROS.INVENTORY.USER}`, and `{$ROS.INVENTORY.PASSWORD}` (secret text). No account credentials are included. Establish REST access and certificate trust using your existing device policy. The two empty credential macros deliberately cause a clear item error until configured.

Verify `mikrotik.inventory.bridge-vlans.json` in Latest data. Each interface row reports its bridge, tagged VLAN IDs, actual untagged VLAN and PVID. SNMP interface inventory must already have imported those names. Unique existing site VLANs are reused; otherwise source-specific VLAN groups scoped to the site hold discovered VLANs. Complete membership rows replace assignments; incomplete rows add known tagged memberships and preserve unproven values. Shared VLAN definitions are not deleted.

For LACP, the LLDP matcher now understands descriptions such as `bond1/ether5` and `bridge1/bond1/ether5`, preferring explicit physical members over a logical Port ID. It also resolves a unique short device/host name when LLDP supplies an FQDN. This does not infer member pairing from a bond MAC: if the LLDP snapshot contains only an aggregate name and no physical member evidence, provide LLDP rows and connection-job skip messages to diagnose collection on the real device.
