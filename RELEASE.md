## 0.1.52

The device tab and Edit Link show dependent ICMP hosts in a four-column table. Main and dependent host names open Zabbix Latest data filtered by host ID in a new tab. No migration or collector update from 0.1.51.

## 0.1.51

Configure dependent host groups and templates for manual creation without enabling automatic synchronization. Only interface types and updating existing dependent hosts require the automatic option.

The Zabbix Connector tab and Edit Link show monitoring state and interface IPs, polling DNS when applicable, and Zabbix interface availability. The most recent standard host ICMP check includes its timestamp when available. Unknown interface availability does not indicate a failed ping.

Restart web and worker services after installation. No migration or collector update from 0.1.50.

## 0.1.50

Manual creation of dependent ICMP hosts on Edit link, new host and bulk forms uses the saved host groups and templates for the selected server. No particular template name is required. Saved choices apply even when automatic synchronization is disabled. Missing selections produce a configuration message. Linking existing hosts does not require new assignments.

Restart web and all worker services. No new migration from 0.1.48 or 0.1.49.

## 0.1.49

Concurrent inventory workers now coordinate dependent ICMP host creation by server and IP. A worker checks Zabbix again under the lock and defers conflicting addresses until the next sync. A failed ownership tag update is retried when the IP matches again. Existing group and template assignments still require explicit opt-in.

From 0.1.48 restart all services after installing the wheel. From 0.1.47 or earlier also apply migration 0025_dependent_icmp. See [upgrade instructions](docs/upgrade.md) for installations with extra workers.

## 0.1.48

Apply migration 0025_dependent_icmp and restart all web and worker processes. Both new options default to off. No collector or template upgrade is required.

On Inventory Sync Settings, enable Sync dependent ICMP hosts and choose interface types plus groups and templates for each participating server. Use ICMP Ping or another suitable template. Editing this global policy requires change access to all Zabbix servers. The API token needs visibility of all candidate hosts and permission to create and update hosts.

During inventory sync, each selected interface IP is matched on the main host's server. Unique matches are linked and tagged. New hosts use the device and interface names, with IP suffixes for multiple addresses. Main hosts, ambiguous matches and conflicting owners are skipped. No automatic deletion occurs. The optional second checkbox replaces direct groups and templates on all linked ICMP hosts, even outside the selected interface types. Leave it off to preserve existing assignments.

## 0.1.47

This release packages the 0.1.46 discovery fixes with all three Zabbix templates, the Debian collector and updated installation guides. The wheel installs the collector and templates under share/netbox-zabbix-connector in the Python environment.

Follow [installation](docs/installation.md) or [upgrade](docs/upgrade.md). From 0.1.46 there are no new migrations or collector changes. Restart all web and worker processes. For older versions apply migrations through 0024_inventory_freshness and check [collector setup](collector/README.md).

For a fresh Zabbix setup import the combined SNMP file and attach only applicable templates. The standalone standard LAG/LACP file is an alternative for updating that part alone. Avoid importing both copies. Use the trapper template for SSH collection.

Run a full inventory cycle after fresh samples arrive. Check bond members, then verify each reciprocal LAG peer under Interface Connections. Physical member cables can coexist with these links. Manually suppressed pairs stay disconnected. If a peer is missing, enable Debug for one cycle and inspect snapshot age, sample skew and conflicting system IDs or keys. Restore the usual logging level afterwards. No connection reset is required.

## 0.1.46 testing

Install the wheel on all NetBox instances and restart the web and RQ services. No migration, template, collector or network map update is required from 0.1.45. Run a new full inventory batch. No cable or logical link cleanup is needed.

RouterOS slave assignments supplement SNMP membership. The topology job can use a fresh bond snapshot when lag_id is missing. Member evidence no longer reserves parent LAGs. A unique reciprocal switch report can fill a missing LACP field. An exact match to a unique fresh 802.3ad bond MAC can identify the peer when member reports are absent. Manual disconnects remain in effect.

## 0.1.45 testing

Upgrade the web and worker wheel, restart all NetBox services and replace collector/collector.py on the Debian SSH server. No migration since 0.1.44. Import zabbix_templates/standard-lag-lacp-zabbix-7.0.yaml with Update existing enabled and Delete missing disabled. Link Standard SNMP LAG Membership to the switch if absent. The MikroTik trapper template is unchanged. Allow a new SNMP poll and SSH collection before running linked inventory.

## 0.1.44 testing

Install on all instances, apply migration 0024 and restart web and worker services. Inventory sync settings now configure maximum snapshot age (30 minutes) and maximum MAC sample time difference (5 minutes). Existing installs keep the previous defaults. Update collector.py separately on the SSH host for the bounded monitor-slaves fallback. No trapper template change.

## 0.1.43 testing

Only validate bridge host overflow items declared by the primary page. Required pages must still be fresh and belong to the same batch. The SSH collector retries unrecognized LACP monitor output with the named bond argument and reports the reason for failure to NetBox. Update collector.py for the retry and diagnostics. No database or template changes since 0.1.42.

## 0.1.42 testing

Fixes KeyError 'name' when opening Device > Interfaces in 0.1.41. Preserves the native Name column and saved preferences along with VLAN columns and LAG actions. No migration, inventory reset or collector update is needed from 0.1.41.

## 0.1.41 testing

Restores the native DeviceInterfaceTable preference key on Device > Interfaces. The default layout includes Untagged VLAN and Tagged VLANs. Saved native user and site column settings take precedence. Use Configure Table to add either column to a saved layout. This display fix does not change inventory records. No new migrations or collector changes since 0.1.40.

## 0.1.40 testing

Enable Debug in Inventory sync settings to trace VLANs, parent LAG mappings, MAC owners, matching decisions and the final peer in the connection discovery job. Restart web and worker processes after upgrading. No changes to the schema, SSH collector or templates since 0.1.39.

## 0.1.39 testing

Disconnect a discovered LAG pair from the interface toolbar or Device > Interfaces. Confirmation disables that pair until explicitly reconnected. Member cables stay connected. Replace collector/collector.py on the SSH host to send VLAN parent metadata and run the collector before synchronizing. No migration or trapper template change since 0.1.38. Restart all NetBox web and worker services after installing the wheel.

## 0.1.38 testing

Connect logically is available in the LAG interface toolbar and Device > Interfaces > Connection. A manual connection displays Disconnect logical link. Users need change access to the interface. No new migration since 0.1.37. Restart the web service and all workers after installation.

## 0.1.37 testing

Install on all instances, apply migration 0023 with python manage.py migrate netbox_zabbix_connector and restart the web and RQ services. The migration makes ownership optional for manual LAG links. Keep existing cables and logical links. Run linked inventory once after upgrade. See docs/logical_connections.md for manual pairing and disconnect behavior.

## 0.1.36 testing

Back up the database and pause the inventory workers. Install the new wheel on web and worker instances, run python manage.py migrate netbox_zabbix_connector and restart the services. Migration 0022 adds the logging level, managed connection tracking and support for aggregates without IP addresses. No SSH collector or template upgrade is required if mikrotik.ssh.interfaces.json already contains type.

Review [managed connection behavior](docs/logical_connections.md) before enabling the next batch. This version can automatically create native VPN tunnels and physical cables, and retire managed records after one confirmed change. Previously unmarked cables remain untouched.

## 0.1.35 testing

Back up the database and stop inventory workers before upgrading. Install the wheel in web and worker environments and run python manage.py migrate netbox_zabbix_connector before restarting. Migration 0020 copies existing valid pairings to the indexed LogicalConnection table. Migration 0021 removes the former JSON field. Run linked inventory once to refresh verification timestamps.

Virtual peers still appear under DCIM → Interface Connections. Inferred links do not create cables or change interface types. See [logical connection queries](docs/logical_connections.md) for integration with network maps.

## 0.1.34 testing

After installing the wheel, run python manage.py migrate netbox_zabbix_connector before starting the web and worker processes. Back up the database before upgrading. Migration 0019 transfers the inferred pairs of 0.1.33 to existing main device link records and removes the old inference table. Clean installs skip that table. Run linked inventory to refresh.

See DCIM → Interface Connections (/dcim/interface-connections/). Both directions of each IPv4 /30 pair appear with Type Virtual and no cable. The plugin extends the existing list and its table export. NetBox has no writable virtual connection model here. These peer records do not change interface types, set reachability, create CablePath entries or affect native physical tracing. The Zabbix Connector must be enabled to display them. Users must have view permission for both devices, both interfaces and both addresses.

## 0.1.33 testing

Run NetBox migrations (0018_logical_links) after upgrading and before restarting web and workers. Run the linked inventory job. Discovered Connections and the device connector tab list inferred IPv4 /30 logical links separately from MAC observations. Clear MAC filters to see logical links.

The final discovery pass checks active /30 addresses assigned to two free interfaces on different devices in one VRF. At least one device must have completed inventory. A linked peer must also have completed inventory. The other endpoint may be an unlinked NetBox device. Existing cables, marked connections, wireless links, ambiguous peers and duplicate addresses prevent creation. Matching runs once per cycle after physical discovery. Only connector-owned inferred links are reconciled. No cables or physical paths are created by subnet inference.

## 0.1.32 testing

Automatic inventory checks the current Zabbix technical hostname against site slugs before importing components. Only devices still assigned to the configured default site can move. The unique longest case-insensitive match wins. No default or a tie leaves the site unchanged. Site validation failures are logged and inventory continues. No new migration.

## 0.1.31 testing

Sync from Zabbix suggests the site whose slug occurs in the technical hostname, ignoring case. The longest matching slug wins. Ties and absent matches keep the usual defaults. The creation form remains editable. Linking a main host updates existing devices only when their current site is the configured default and a different site matches. Review the proposed site before applying.

## 0.1.30 testing

Sync to Zabbix supports copying host groups to checked rows for both new and existing hosts. Existing assignments are retained. Each sync page remembers the last applied filters in NetBox user preferences. Reset clears that page only. No migration required.

## 0.1.29 testing

In Sync to Zabbix, choose shared template groups and templates, then Copy templates to checked rows. Review individual rows before Apply selected rows. Copy replaces pending template selections, including creation defaults. Existing hosts keep their assignments. No migration or collector update.

## 0.1.28 testing

Update host templates independently from host groups. Select template groups to prefill Templates and remove unwanted entries before saving. Only the final list applies. On the current host, deselecting an existing template unlinks it. New links and bulk linking only add missing selections. Reload the page to see new groups. Allow templategroup.get and template.get for the Zabbix API account. No migration required.

## 0.1.27 testing

Select template groups when creating or editing a device link or in Sync to Zabbix under Additional parameters. Saving adds missing templates from the selected groups once to the main host. Existing templates stay linked unless you explicitly edit the individual assignments. Group membership changes require selecting the group again. No migration or collector update.

## 0.1.26 testing

Filter Discovered Connections by device, MAC owner and known owners only. Cable forms preselect available discovered interfaces including logical ports. Select physical endpoints before saving. No new migration.

## 0.1.25 testing

Add cable is available for MAC owners without a reported neighbor. Select the local physical interface for unresolved ports or a free LAG member for bonds. Previous observations require manual remote port selection. No new migration.

## 0.1.24 testing

Keep uncabled local ports visible when a learned MAC belongs to a busy remote interface. Show missing devices from the last 12 discovery jobs within 24 hours as read-only history. Preserve SSH review data when another inventory table fails. No migration required.

## 0.1.23 testing

Discovered Connections hides observations with cabled endpoints. Users with cable creation permission can select Add cable on an available physical interface, verify the remote device and port, then select Create cable. Upgrade the plugin wheel and restart web and worker services. No new database migration or template change. Includes the optional HTTP API and LACP collector fixes.

## 0.1.22 testing

[Automatic Zabbix target discovery](collector/README.md) for Debian SSH polling. Collector-only upgrade from 0.1.21. No new migration or template changes.

## 0.1.21 testing

Debian collector supports SSH password files and automatic first-use host key enrollment. See [setup and upgrade](collector/README.md). Existing key configurations remain strict. No new NetBox migration or template changes.

## 0.1.20 testing

Adds an optional [Debian SSH collector](collector/README.md), RouterOS trapper template and Discovered Connections review page. Restart web and worker processes after upgrading. No new database migration. Hardware validation pending.

# NetBox Zabbix Connector 0.1.19 — testing release

Testing build for NetBox 4.7.x, validated on NetBox 4.7.6 with Zabbix 7.0.32. Install the supplied wheel; this build is not published to PyPI.

This release adds Russian and Ukrainian interface translations that follow NetBox's per-user language preference. Menus, device tabs, forms, help text, confirmations, dynamic searches and bulk-page controls are localized. English remains the source language. Object names, Zabbix template names, technical identifiers and external API responses retain their original values. Detailed background diagnostic logs may remain English.

The wheel includes editable Django PO catalogs and compiled MO catalogs. Deployment does not require gettext or a separate plugin language setting. No schema migration is added after 0017_import_defaults.

Translated documentation is included under docs/ru and docs/uk: user manual, Docker/Debian installation, upgrade/parallel workers and bulk synchronization. English remains available with links between languages.

Existing capabilities include permanent main/dependent host links, bulk import in both directions, monitoring statistics, independent per-device inventory jobs, guarded per-table reconciliation, device Change Log, polling primary IP, physical LLDP/FDB connections and optional RouterOS bridge VLAN collection. The current Zabbix 7.0 combined YAML is included.

Validation: all 84 plugin templates compile; authenticated NetBox request checks pass after saving Russian, Ukrainian and English language preferences, including menu, forms, device linking, both bulk selection pages, bulk parameters, settings and dynamic search text. Translation catalogs compile and round-trip through Python gettext. Portable wheel contents are checked for both languages.

Use docs/installation.md for a new installation and docs/upgrade.md for an existing one. Keep web and all worker instances on the same package/configuration. This bundle contains no sample-server credentials or API tokens. Dependency downloads need network access or an offline wheelhouse.

Physical connector candidates require verification. SNMP visibility varies by device/model; verify inventory and cables on a small test group before wider use.
