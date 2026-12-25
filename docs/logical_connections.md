# Connection discovery in 0.1.39

Run the linked inventory batch after both devices have reported. The connection job evaluates each pair after inventory import. Review VPN → Tunnels, DCIM → Cables, DCIM → Interface Connections and the connection job log.

## Tunnels

A unique pair of usable IPv4 addresses on one /30 in one VRF can create a native NetBox tunnel with two peer terminations. Both endpoints must be eligible virtual or tunnel interfaces on different devices. The job skips cabled, wireless, marked, occupied, ambiguous and disabled pairs. The job does not change virtual interfaces to Other. VLANs, bridges, LAGs and loopbacks identified by type or conventional names are excluded. The /30 addresses represent the inside network. Outside IPs are left blank.

The existing MikroTik SSH interfaces snapshot supplies the RouterOS type even when the interface has a custom name. Recognized types include WireGuard, GRE, L2TP, IPIP, OpenVPN and PPTP. If no recognized type is available, the job checks both names for wg, wireguard, gre and l2tp prefixes without regard to case. A conflict or unknown protocol uses IP-in-IP with “encapsulation unverified” in the description. These placeholders count as IP-in-IP in NetBox reports. Check them before relying on protocol counts. A later SSH report can correct a managed tunnel.

Existing manual cables such as a cable between two WireGuard ports remain in place. To switch a specific manually cabled pair to Tunnel, verify the /30 and remove that cable yourself before running the batch.

## Aggregates and cables

Explicit LLDP or CDP member identifiers take priority. Shared MACs and LACP partner port numbers alone cannot select individual members. A unique aggregate match creates an indexed virtual LAG link without requiring IP addresses. A direct cable between two member ports can establish the parent LAG pair. Parallel members produce one aggregate edge. Ambiguous parent matches are skipped. The member cables remain visible and independent.

To create a manual link, select **Connect logically** in the LAG interface toolbar or the **Connection** column of Device > Interfaces, select the remote device and its LAG, then save. Both interfaces require view and change access. No Zabbix assignment is required. Saving a discovered pair makes it manual. Use **Disconnect logical link** on either end of an automatic or manual LAG pair. Confirm the displayed endpoints. Confirming disables automatic recreation of that pair until you explicitly reconnect it. Disconnect before changing peers. The operation leaves member cables in place.

View peers under Device → Interfaces and DCIM → Interface Connections. Network Map 1.3.10 adds independent LAG and member cable controls. Manual links share the LogicalConnection table with discovered links. Do not clear the entire table to refresh discovery.

A one-sided learned MAC can identify a peer when both ports have populated forwarding data within both configured freshness limits. Shared third-party MACs or conflicting candidates prevent that match. MAC learning can miss intermediate equipment. Inspect ZBX-AUTO cables after the first run.

A ZBX-AUTO label or name identifies new managed records. The job tracks IDs and change timestamps separately. It leaves pre-upgrade cables and operator-edited records alone. A healthy batch can retire a managed connection after one confirmed change or loss. Missing data alone does not establish loss. Indexed inferred edges use active and stale status. Logical links remain available to the network map and interface list.

### MikroTik VLAN trunks

Replace the SSH collector with the 0.1.39 version and run it once before inventory synchronization. The existing interfaces trapper key now includes parent_interface and vlan_id. No template change is needed. Existing NetBox interface parent relationships also work. Discovery follows VLAN parent chains and resolves bridge VLANs only when one tagged port leads to a LAG. Both the learned MAC and its owner are evaluated at the aggregate. A routed VLAN ARP snapshot can corroborate forwarding data from the other side. Two ARP tables alone cannot create a link. Enable Debug to see VLAN MAC mappings and ambiguous bridge skips.

### VLAN over VRRP and LACP

The collector reports the VRRP parent through mikrotik.ssh.interfaces.json. The job retains the VLAN ID across the VRRP layer, follows the filtering bridge and resolves a unique tagged LAG trunk. Debug logs show the interface path. A shared VRRP address is not a router identity.

For direct aggregate matching, update Standard SNMP LAG Membership on the switch. Check std.snmp.inventory.lag.json for actor_system, actor_key, partner_system and partner_key in aggregators. These fields require the corresponding IEEE8023-LAG-MIB columns on the switch. SSH data uses the bond MAC as the local system ID and the synchronized member reports in mikrotik.ssh.lacp.json for the keys and partner. Reciprocal, unambiguous tuples within the configured freshness limits can establish a logical aggregate without a forwarding table. A custom LACP system ID differing from the reported bond MAC prevents this match. Member cables still require separate evidence. The logical pair can be disabled from either endpoint.

### Mixed SSH and SNMP membership

Fresh, unambiguous SSH slave assignments replace matching SNMP member rows while preserving aggregate identities, available ifIndexes and unrelated members. Debug messages include SSH bond membership and LACP SSH membership fallback. Physical neighbor reports reserve individual ports only.

A unique three-field match can recover one missing local identity field from a full switch report. When member observations are absent, a switch partner system ID must match exactly one fresh enabled 802.3ad bond MAC and one switch aggregate. Shared keys alone never identify a peer. A manual disconnect still suppresses the pair.

## Inventory sync settings

Maximum snapshot age (minutes) defaults to 30 and accepts 1–1440. It covers SSH snapshots and topology evidence including SNMP FDB, LLDP and LACP. The general inventory ceiling remains 24 hours. Allow enough time for the collector run, its timer delay and the NetBox queue.

Maximum MAC sample time difference (minutes) defaults to 5 and accepts 0–1440. Zero requires matching timestamps. Both ports must also satisfy the age limit. The same limits protect managed cable and LAG cleanup. Increase the difference only enough to accommodate staggered polling because unrelated observations can otherwise appear simultaneous. Neither setting changes the collector schedule.

## Logging

Under Zabbix Connector → Inventory sync settings, choose Debug for per-object details, Info for normal progress (default), Warning for exceptions and warnings, or Error for failures only. Changes apply to new jobs. NetBox job statuses and change history remain independent.

Start a fresh inventory batch after enabling Debug. In Jobs, open **Zabbix Inventory Connection Discovery** for that batch. Filter the job log for the device name, interface ID or MAC. Start with the source observation (port, VLAN ID, reported parent, MAC and sample age). Unknown means the row and its parent metadata contained no VLAN ID. Follow the effective parent LAG, MAC owner and matching decision. A candidate must also pass uniqueness, member cable, occupancy and manual override checks. Look for **LAG result** to see the final peer. If the device is absent, check its child inventory job for missing snapshots, unavailable polling or errors.

Debug can produce multiple entries per learned address and includes network identifiers. Set the level back to Info or Warning after troubleshooting.

## Network map integration

Use one queryset to get active logical edges touching any displayed interface. Pass the NetBox user to enforce visibility of both devices, interfaces and addresses.

~~~python
from netbox_zabbix_connector.models import LogicalConnection

edges = (
    LogicalConnection.objects.active()
    .visible_to(request.user)
    .for_interfaces(interface_ids)
    .values('interface_a_id', 'interface_b_id', 'prefix', 'vrf_id',
            'connection_type', 'source', 'last_verified')
)
~~~

For an induced map containing only endpoints inside the selection, replace for_interfaces with filter(interface_a_id__in=interface_ids, interface_b_id__in=interface_ids). If the map starts from device IDs, filter on interface_a__device_id and interface_b__device_id. Use values or values_list to avoid individual endpoint lookups. Each endpoint foreign key is indexed. The table also indexes connection type, prefix, VRF with prefix, and status with discovery source. A unique ordered pair constraint prevents reversed duplicates.

Address matching runs in the job. The display uses stored peers and checks current endpoint availability. Changes to subnet masks and VRFs take effect after the next successful discovery. Imported records have no last_verified timestamp until then. This queryset is for logical links only. Load physical topology separately.
