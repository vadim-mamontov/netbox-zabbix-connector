# NetBox Zabbix Connector — user manual

[Русский](ru/user_manual.md) · [Українська](uk/user_manual.md)

Applies to testing release **0.1.19**. Target: NetBox **4.7.x**. Sample validation: NetBox **4.7.6**, Zabbix **7.0.32**. The supplied inventory template export targets Zabbix **7.0**.

## 1. Purpose and scope

The plugin connects NetBox's device records to Zabbix's monitored hosts. It supports deliberate host linking, bulk onboarding in either direction, operational visibility, and scheduled import of observed inventory into NetBox.

The goals are to:

- Maintain a durable association between a NetBox device and its main Zabbix host.
- Represent additional interface reachability checks as dependent ICMP hosts.
- Reduce repeated entry of hardware and interface inventory.
- Make changes reviewable through editable bulk forms, synchronization job logs, and the device Change Log.
- Process devices independently so a slow or failed device does not hold up an entire inventory batch.

A link is an association, not a request to overwrite every field in both systems. Automatic inventory synchronization reads Zabbix and updates supported NetBox inventory. NetBox device names are preserved. Bulk creation and host editing are explicit user actions.

This fork retains nbxSync's configuration-group, assignment, proxy, macro, tag, template and maintenance features. Its inherited outbound host synchronization is separate from the linked-device inventory workflow. The installation guide disables that outbound synchronization for initial testing; enable it only after reviewing the intended ownership of those settings.

## 2. How synchronization works

```mermaid
flowchart TD
    A[Configure a Zabbix server and inventory templates] --> B[Link an existing device or use a bulk sync page]
    B --> C[Scheduler checks whether inventory is due]
    C --> D[One inventory job per linked main device]
    D --> E[Independent JSON table updates and reconciliation]
    E --> F[Set primary IP from the main polling endpoint]
    F --> G[Save inventory results and topology snapshots]
    G --> H[Connection job waits for all inventory jobs]
    H --> I[Match physical endpoints and create supported cables]
    E --> J[Device Change Log and job logs]
    I --> J
```

Multiple RQ worker processes can run device jobs concurrently. A PostgreSQL advisory lock prevents concurrent plugin inventory jobs from modifying the same device. The lock is released when the worker's database session ends.

Each populated JSON table is processed independently. A failed table rolls back its transaction; other tables continue. A later connection job processes snapshots from device jobs whose inventory phase succeeded. It can continue when other device jobs fail.

The scheduled parent job completing means dispatch finished. Check its child inventory jobs and the connection job to determine whether the entire batch succeeded.

## 3. Installation and first-use checklist

Use the [installation guide](installation.md) for Docker and Debian virtual environments. For an existing installation, follow the [upgrade guide](upgrade.md). Install the same wheel and configuration on the web service and every worker. Apply migrations through **0017_import_defaults**.

Before the first inventory run:

1. Configure a reachable Zabbix API endpoint and token.
2. Import the supplied combined SNMP inventory template YAML into Zabbix.
3. Attach the relevant collection templates to each monitored host. A complete set of every vendor's templates is not required.
4. Configure SNMP access and wait for populated JSON items in Zabbix Latest data.
5. Link one test device, configure import defaults, and review its first run before expanding coverage.

The web service and workers must both reach Zabbix. A Docker container's `localhost` refers to that container. Use a reachable DNS name, container service name, or server address.

Zabbix read permissions must cover the hosts, inventory and items being imported. Creating/removing hosts, changing host groups/templates and tagging dependents additionally require suitable write permissions and API access. NetBox users need access to the relevant plugin pages and permissions for the objects they create, modify or delete.

## 4. Navigation

The plugin menu is **Zabbix Connector**.

| Page or tab | Use |
|---|---|
| Servers | Configure Zabbix API connections and import templates |
| Templates | Browse imported Zabbix templates; manually refresh the template catalog |
| Proxies / Proxy Groups | Manage retained proxy integration features |
| Hostgroups / Macros / Tags / Configuration groups | Manage retained configuration and assignment features |
| Maintenance | Manage Zabbix maintenance integration |
| Sync to Zabbix | Select NetBox devices and review Zabbix linking/creation parameters |
| Sync from Zabbix | Select Zabbix hosts and review NetBox linking/creation parameters |
| Inventory Sync Settings | Enable inventory jobs, choose their run interval, and set import defaults |
| Device → Zabbix Connector | View and edit the device's main and dependent host links |
| Device → Zabbix Stats | View monitoring status and available problem/event information |
| NetBox → Jobs | Inspect scheduler, device inventory and connection jobs |
| Device → Change Log | Review inventory creates, updates and deletions with before/after data |

NetBox's standard empty-tab behavior is retained: an Interfaces tab may be hidden when no interfaces exist.

## 5. Configure the Zabbix connection and template catalog

Open **Zabbix Connector → Servers** and add a server with:

- A descriptive name.
- The full API endpoint, such as `https://zabbix.example/api_jsonrpc.php`.
- An API token with the required permissions.
- The appropriate HTTPS certificate-validation setting.

Internal Docker hostnames are accepted. Save the server, then use **Sync Templates** on its page to import that server's template catalog. The same button on the main Templates list requests a refresh across configured servers. Manual template imports can run when automatic synchronization is disabled for a server.

The button queues a NetBox job. Inspect **Zabbix Sync Templates job** for results and errors, then refresh the Templates page. Templates are matched by remote template ID and server; subsequent imports update existing records. Catalog records not returned by the API are preserved because missing API visibility does not prove deletion.

Importing a template into the NetBox catalog does not attach that template to a Zabbix host.

## 6. Link and manage a single device

### Link an existing host

1. Open a NetBox device's **Zabbix Connector** tab.
2. Choose **Link an existing host or create a new one**.
3. Select a Zabbix server. The initial search is filled with the NetBox device name.
4. Choose **Link to an existing device** and select the intended Zabbix host. Search updates while typing.
5. Optionally select dependent ICMP hosts or create additional ICMP hosts for selected device interface/IP pairs.
6. Save the link and review the displayed server, host ID and remote-host check.

A host search does not automatically switch to Create mode. Choose that mode explicitly when needed. A selected main host cannot also be a dependent host.

### Create a Zabbix host

Choose **Create a new Zabbix host** and review the technical hostname, visible name, interface address, agent type, host groups and templates. The form exposes additional settings for Agent, SNMP, IPMI and JMX. Select optional dependent ICMP hosts for interface/IP pairs, then submit **Create Host and Link**.

Choose templates whose required polling interface exists on the host. For example, SNMP templates require an appropriately configured SNMP interface and credentials.

### Modify a link or its host settings

Click **Modify**. Existing link information stays visible above the form. The existing-host section is captioned **Edit link to zabbix**.

- Change the linked host, dependent selection, or dependent ICMP creation options.
- To edit the current main host's groups/templates, check **Update the currently linked host's groups and templates**. The multiselect controls are disabled until checked and are prefilled from Zabbix.
- Keep at least one host group selected. Removing a template uses unlink rather than unlink-and-clear.
- If changing the main host, save that new link first, then reopen Modify to edit its assignments.
- Use **Save Link** or **Cancel** at the bottom.

The group/template editor changes the current main host. Existing dependent hosts keep their own assignments. Newly created ICMP dependents use the dependent groups and templates saved for this server in Inventory Sync Settings, even when automatic sync is off.

### Unlink versus remove

| Action | Effect |
|---|---|
| Unlink | Removes the local main/dependent associations and keeps the Zabbix hosts |
| Remove from Zabbix | Removes the remote main host and its linked dependent ICMP hosts, then removes local links |
| Deselect a dependent while editing | Removes that association; keeps its remote host by default |
| Delete removed dependent hosts from Zabbix | Also deletes the deselected dependent hosts remotely when saving |

Removal actions request confirmation. Dependent hosts are marked with 
etbox_host_type=dependent_icmp`, 
etbox_parent_hostid` and 
etbox_device_id` tags.

## 7. Bulk Sync to Zabbix

1. Open **Sync to Zabbix** and select the target server.
2. Filter NetBox devices by name, site, role, status, serial number or link status.
3. Select individual rows or **Select all rows matching the current filters**.
4. Continue to the parameters page using the button above or below the table.
5. Review each checked row's suggested existing host or Create mode.
6. Expand **Additional parameters** to review groups, templates, agent settings and ICMP dependents.
7. Apply the selected rows.

Suggestions use names, device/interface addresses, serial numbers and existing permanent links. They are suggestions for review rather than proof that two records identify the same hardware.

Each applied row reports its result. Failed rows remain editable; successful rows are unchecked. The selection token expires after an hour. If it expires, select the devices again.

## 8. Bulk Sync from Zabbix

### Select source hosts

Choose the Zabbix server and combine the available filters:

- Name, IP substring or serial number.
- Tag name/value.
- Main or dependent ICMP host classification.
- **Unlinked hosts only**, excluding main and dependent links already stored for that server.
- **Host groups**, matching any selected group; an empty selection means all groups.

The table displays polling methods such as ICMP, SNMP, Agent, active Agent, IPMI or JMX. Mixed methods can appear together. Labels use enabled item types where available and otherwise fall back to configured interfaces.

### Review destination parameters

For each selected host, choose:

- **Link to an existing device**.
- **Link as dependent ICMP host**.
- **Create a new NetBox device**.

For a new device, review its name, site, role, device type, status and serial number. Additional parameters include platform and description. The initial import can create interfaces/IPs from host polling interfaces; detailed JSON inventory is populated by the scheduled inventory workflow.

Device type suggestions consider existing permitted NetBox types, Zabbix hardware/model fields, model items, system descriptions, manufacturer aliases and a unique reported chassis. Role suggestions consider role tags, inventory, templates and groups. Unmatched or ambiguous type suggestions explain the data considered. Distinct model variants, including `+` variants, are not intentionally merged.

A unique suggestion overrides the configured type/role default. Unresolved fields use configured defaults; without a default they remain blank for review. Generating suggestions does not create manufacturers or device types. Values remain editable before applying.

Dependent ICMP rows can target an existing device or a main host being imported in the same batch. Main rows are applied before dependent rows. See the [bulk workflow reference](bulk_synchronization.md) for further details.

## 9. Inventory settings and collection templates

### Menu settings

| Setting | Meaning |
|---|---|
| Enabled | Allows new periodic inventory batches to be dispatched; disabling it does not cancel jobs already queued/running |
| Run interval (minutes) | Minimum time between inventory batch dispatches; default 60 minutes |
| Default import site | Site used for new-device bulk import defaults |
| Default import device type | Fallback when no unique model/vendor match is found |
| Default import role | Fallback when no unique role match is found |
| Last scheduled run | Last batch dispatch time, not completion of every device job |

### Deployment configuration

These parameters go in the plugin's existing `PLUGINS_CONFIG` entry. Restart the web service and all workers after changing them.

```python
'netbox_zabbix_connector': {
    'inventory_scheduler_interval_minutes': 1,
    'inventory_device_timeout_seconds': 900,
    'inventory_connections_timeout_seconds': 1800,
    'inventory_api_timeout_seconds': 30,
}
```

The scheduler check interval controls how often due work is checked. It is separate from the menu's run interval. Queue delay and worker availability also affect actual start time. The shared Zabbix connection helper applies the API request timeout to plugin API requests.

### Choose templates by capability

| Template | Attach to |
|---|---|
| Standard SNMP Interface IPv4 Inventory | SNMP devices requiring interface/IP inventory, including Cisco, MikroTik, FortiGate and managed switches |
| Standard SNMP IPv4 ARP | Routers, firewalls and Layer 3 devices exposing neighbor tables |
| Standard SNMP MAC FDB Q-BRIDGE | Switching/bridging devices exposing VLAN-aware forwarding tables |
| Standard SNMP MAC FDB BRIDGE | Devices needing the legacy forwarding-table fallback |
| Standard SNMP Hardware and Connector Inventory | Devices exposing ENTITY-MIB and relevant connector evidence |
| Standard SNMP LAG Membership | Devices exposing aggregate/member relationships |
| MikroTik Bridge VLAN Inventory by HTTP | RouterOS 7 bridge VLAN filtering; requires configured read-only HTTPS REST access |
| Standard SNMP LLDP Neighbors | Devices exposing physical-neighbor port evidence, including LACP member links |
| Cisco Interface Inventory by SNMP | Optional Cisco IPv4/ARP/Q-BRIDGE collection; overlaps standard collectors |
| Cisco BRIDGE FDB by SNMP VLAN Context | Cisco VLAN-specific SNMP contexts where required |

Use the applicable standard collectors on other vendors where their MIBs are supported. Prefer Q-BRIDGE or its BRIDGE fallback according to actual support. Unsupported/empty collections do not prevent other tables from importing.

Reimport the supplied YAML with updates to existing items enabled after upgrading collection fields. The filename still includes `v2`; the current release's file also includes interface details and LLDP. Do not substitute the separate experimental 
bx.inventory.json[...]` / 
bx.review.json[...]` vendor profiles: their keys/schema are not imported by this plugin release.

## 10. What automatic inventory changes

| Data | NetBox handling |
|---|---|
| Device name | Preserved |
| Manufacturer/model | Reuses a matching type or creates a type/manufacturer when sufficient automatic inventory data exists |
| Serial number | Updates from reported inventory |
| Interfaces | Matches tracked identifiers and existing names; updates supported reported fields |
| Interface details | Description/alias, MTU, speed, duplex, enabled state and other explicitly reported supported fields; missing values are preserved |
| Logical interface type | Uses reported ifType or recognizable VLAN/VPN/loopback/bridge/LAG naming |
| Interface MAC | Uses NetBox MACAddress records and the primary-MAC relationship |
| Interface IPs | Imports configured addresses; skips addresses assigned to another interface |
| LAG membership | Applies attached or unambiguous stack-inferred membership; ambiguous/selected-only evidence is skipped |
| Hardware | Identified replaceable modules/PSUs become installed Modules; other supported hardware becomes Inventory Items |
| Console/power connectors | Creates supported candidates with a physical-verification note |
| VLAN/parent/bridge relations | Applies explicit resolvable relationships; the optional RouterOS bridge collector also creates source-scoped VLAN definitions when needed |
| Physical connections | Matches supported forwarding/LLDP evidence to existing endpoints; does not replace conflicting cables |

NetBox speed is stored in kbps. Administrative status controls Enabled; operational link-down does not mean administratively disabled.

### Primary polling IP

After interface inventory, the job selects an explicit main polling IP from Zabbix. With multiple main endpoints, SNMP is preferred, followed by Agent, IPMI and JMX. It updates the corresponding NetBox primary IPv4 or IPv6 field.

A matching on-device IP/interface is reused. A new or unassigned polling IP can be attached to a virtual **Zabbix management** interface, using a host prefix when none was reported. An address assigned to another device is skipped. DNS-only targets and ambiguous duplicate routing-domain matches preserve the current primary.

### Updates and stale-object removal

Records managed by synchronization are tracked per link and source table. Matching imports update records; stable identifiers allow supported renames to reuse records.

A healthy populated table can remove its own stale tracked records independently. Missing, empty, stale or failed tables preserve their records. Shared records stay while another source table still owns them. Records predating tracking are adopted when matched; the plugin does not scan and delete all manually maintained inventory.

The API reader rejects unsupported/disabled items, malformed snapshots and values older than 24 hours. Host availability reported unavailable prevents that device import; unknown availability permits updates from valid data but suppresses removal. Duplicate IP conflicts are logged and skipped without preventing other table actions.

**Physical cables are not deleted merely because an FDB or LLDP neighbor disappears.** Those observations can be transient. Shared manufacturer/device/module type definitions are retained.

## 11. Physical connections and LACP

A learned forwarding MAC does not prove an individual LACP member pairing. A bond may share a MAC with several member/bridge interfaces. Such ambiguous matches and logical aggregate endpoints are skipped and logged.

For physical member cables:

1. Enable LLDP on the actual member ports and permit LLDP-MIB reads through SNMP.
2. Attach **Standard SNMP LLDP Neighbors**, for example to the Cisco switch.
3. Import interfaces for both endpoints and maintain LAG membership through the LAG template where available.
4. Confirm LLDP JSON identifies physical local and remote ports and the remote system name matches a NetBox device or linked Zabbix host.
5. Review the connection job and device Change Log.

The importer recognizes supported port-name abbreviations but requires a unique endpoint. A reported logical bond/port-channel, unknown peer, ambiguous MAC or existing conflicting cable prevents creation and produces a diagnostic log message. Unresolved peers can be retried in a later batch.

### RouterOS bridge VLAN filtering

The interface and forwarding-table SNMP snapshots do not contain bridge VLAN-filtering membership. For RouterOS 7, attach **MikroTik Bridge VLAN Inventory by HTTP** and configure `{$ROS.INVENTORY.URL}`, `{$ROS.INVENTORY.USER}` and the secret `{$ROS.INVENTORY.PASSWORD}` on that host. The URL ends in `/rest`; the Zabbix server/proxy must be able to read bridge, bridge port and bridge VLAN tables over HTTPS with a dedicated read-only account.

Inspect `mikrotik.inventory.bridge-vlans.json` in Latest data. It reports explicit tagged/untagged memberships and PVIDs. Existing interfaces must already be imported. Unique site VLANs are reused; otherwise a site-scoped, device/bridge-specific group holds the discovered VLANs. Complete rows replace memberships; incomplete rows preserve unknown memberships. VLAN definitions are retained. No VLAN membership is inferred from a forwarding MAC or interface name.

LLDP matching accepts explicit physical descriptions such as `bond1/ether5` and `bridge1/bond1/ether5`, and can resolve a unique short device name from an FQDN. If the collected row still reports only a bond without a physical member, inspect the device's neighbor configuration and share that row with the connection-job skip message.

## 12. Jobs, logs and parallel workers

| Job | Meaning |
|---|---|
| Zabbix Sync Linked Device Inventory | Checks schedule, dispatches devices and records child/follow-up job IDs |
| Zabbix Device Inventory: device-name | Imports one device with its own status, timeout, lock and log |
| Zabbix Inventory Connection Discovery | Waits for the inventory batch and processes usable saved topology snapshots |
| Zabbix Sync Templates job | Imports the Zabbix template catalog |

Device jobs appear in the global Jobs list, identified by name and data. NetBox 4.7 does not permit their native Job object association with Device; actual inventory changes still appear on the device Change Log.

Logs record source device/host, table health/row counts, skipped fields/IPs, updates/removals, cable matching decisions and failures. Progress is periodically saved; an open table transaction may delay visibility until commit. Native device Change Log entries include before/after values and synchronization provenance. Unchanged imports add no change entries.

Install two to four worker processes to parallelize device jobs. Merely increasing the menu run frequency does not increase concurrency. All workers must use the same code/configuration, PostgreSQL and task Redis, and listen to the low queue. The connection phase remains serial. See the [multi-worker upgrade instructions](upgrade.md#parallel-inventory-workers) for Docker scaling and a second Debian service.

## 13. Troubleshooting

| Symptom | Check |
|---|---|
| No hosts/devices appear | Selected server, API/user permissions, filters and host-group selection |
| No usable JSON | Relevant templates are attached, SNMP view/credentials, Latest data, item errors, schema and last update time |
| Some tables update and others do not | Per-table logs; missing/empty/failed tables are intentionally independent |
| Device type is not suggested | Row explanation, exact model/manufacturer, item model values and NetBox permissions; configure a fallback |
| Duplicate IP warning | Address remains assigned to its existing interface; other inventory continues |
| No physical cable | LLDP physical port evidence, peer inventory, ambiguous/shared MACs, LAG endpoints or occupied ports |
| Template catalog is not refreshed immediately | Sync Templates queues a job; inspect its result and reload the page |
| Parent sync job completed but data is still changing | Inspect its independent device jobs and dependent connection job |
| Job stays running | Check worker process/heartbeat, worker logs, Zabbix response time, PostgreSQL waits and configured job timeouts |
| Jobs stay pending | Worker queue subscriptions, Redis connection, worker count and dependency state |

For Docker, useful initial commands are:

```bash
docker compose ps
docker compose logs --since 2h --tail 1000 netbox-worker
docker stats --no-stream
```

For Debian:

```bash
sudo systemctl status netbox-rq --no-pager
sudo journalctl -u netbox-rq --since '2 hours ago' --no-pager
```

If a worker died but NetBox still says Running, confirm no worker is executing that job before clearing its status. Preserve the failed record for diagnosis rather than marking it completed or reusing it as a new pending job. Disabling inventory stops new periodic dispatch; it does not cancel active work.

## 14. Practical validation sequence

Start with one device from each vendor and verify:

1. Correct permanent main host link and remote-host check.
2. Correct model/manufacturer and serial, with the NetBox name preserved.
3. Interfaces, descriptions, MTU, speed, MACs and configured IPs match source observations.
4. Primary IP matches the selected explicit polling endpoint.
5. Dependents, LAG membership and connector candidates are represented appropriately.
6. LLDP physical cables match the actual network.
7. A repeated unchanged run reuses records and produces no inventory changes.
8. A missing/failed table preserves its records while other tables continue.
9. Job logs and device Change Log explain the results.

Treat console/power candidates as evidence requiring review. Validate routing-domain assumptions and inferred physical topology on your network before using the imported inventory operationally.

## 15. Interface language

Choose Russian or Ukrainian in your personal NetBox interface preferences and save. Plugin pages follow NetBox’s active language on the next page load; there is no separate plugin language setting. English remains the source language. Device/host/template names, technical keys and external API responses are preserved. Detailed background diagnostic logs may remain English. Compiled translation catalogs ship in the wheel; installing gettext on the deployment server is unnecessary.

## Dependent ICMP hosts

In Inventory Sync Settings, select groups and templates for each participating server. For manual creation leave both checkboxes off. To create hosts automatically, enable Sync dependent ICMP hosts and select interface types. Use ICMP Ping or another suitable template. Editing this global policy requires change access to all Zabbix servers. The API token needs visibility of all candidate hosts and permission to create and update hosts.
