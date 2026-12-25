# MikroTik bridge inventory over SSH

This optional collector runs on the Debian machine allowed to reach the routers. It sends snapshots to Zabbix. NetBox reads only the linked Zabbix host through its existing API connection. No inbound access to Debian, RouterOS REST or LLDP is required for VLAN and learned MAC collection.

## Prepare NetBox and Zabbix

1. Install or upgrade the plugin to 0.1.47 using [the Docker or venv guide](../docs/installation.md). Use the new wheel in both web and worker environments, restart both and check the low queue worker. There is no new migration for this feature. With a wheel installation, look under the Python environment's share/netbox-zabbix-connector directory for collector and zabbix_templates.
2. In Zabbix 7.0 open Data collection → Templates → Import. Import [mikrotik-ssh-trapper.yaml](../zabbix_templates/mikrotik-ssh-trapper.yaml). Link **MikroTik SSH inventory by trapper** only to the MikroTik hosts you intend to poll. Keep vendor SNMP templates for additional inventory. Remove the optional REST bridge collection from these hosts if SSH should supply VLANs. Existing usable REST VLAN data and standard SNMP interface, IPv4 and LAG snapshots take precedence per table.
3. Override the host macro `{$SSH.COLLECTOR.IP}` with the collector source IP as observed by the Zabbix receiver, accounting for NAT. The template initially permits only loopback. Allow Debian outbound TCP to the Zabbix server or responsible proxy on 10051 and to each router on its SSH port. Use separate configs for different receivers. Ensure the plugin API user can see the host and its latest values.
4. Link each host as the main host of its NetBox device. Configure Inventory Sync Settings and enable scheduled inventory or start the linked inventory job manually. Try one router first and review changes. Preserve a database backup before first use.

## Debian setup

Use a recent RouterOS v7 release supporting :serialize to=json with json.no-string-conversion. Use an dedicated account with read and ssh permissions limited to the collector source. No configuration writes or sensitive export rights are needed. Verify this command interactively on a router first.

```routeros
:foreach r in [/interface bridge vlan print as-value] do={:put [:serialize to=json value=$r options=json.no-string-conversion]}
```

Copy the collector folder to Debian. As root inside that folder run the following once. Existing installations can skip to the password section.

```sh
apt-get update
apt-get install python3 openssh-client zabbix-sender
useradd --system --home-dir /opt/nbx-ssh --shell /usr/sbin/nologin nbx-ssh
install -d -m 755 /opt/nbx-ssh
install -d -m 750 -g nbx-ssh /etc/nbx-ssh
install -m 755 collector.py /opt/nbx-ssh/
install -m 644 nbx-ssh.service nbx-ssh.timer /etc/systemd/system/
```

### Password login and automatic host key enrollment

For new installations and upgrades from 0.1.20 run the following from the new collector directory as root. Existing installations keep their config. No NetBox or Zabbix template update is required for this collector change.

```sh
apt-get install sshpass
install -m 755 collector.py /opt/nbx-ssh/
install -m 644 nbx-ssh.service /etc/systemd/system/
install -d -m 700 -o nbx-ssh -g nbx-ssh /var/lib/nbx-ssh
if [ ! -e /etc/nbx-ssh/config.json ]; then
    install -m 640 -g nbx-ssh config.password.example.json /etc/nbx-ssh/config.json
fi
install -m 640 -g nbx-ssh /dev/null /etc/nbx-ssh/router.password
editor /etc/nbx-ssh/router.password
editor /etc/nbx-ssh/config.json
systemctl daemon-reload
```

Enter only the password on the first line of router.password, without quotes. The install command initializes an empty file. For subsequent password changes use only the editor. The collector passes the file path to sshpass and keeps the password out of command arguments and JSON.

Use [the password example](config.password.example.json). For upgrades remove the global identity field, set user and add these settings inside the existing JSON object.

```json
{
  "user": "inventory",
  "password_file": "/etc/nbx-ssh/router.password",
  "known_hosts": "/var/lib/nbx-ssh/known_hosts",
  "host_key_policy": "accept-new"
}
```

Keep server in the full config. Use discovery below in place of hosts for automatic selection. Each host may override user and specify its own password_file or identity. Specify exactly one authentication method at each level that defines credentials. To retain previously verified keys when upgrading, copy the existing known_hosts file to the new path before first use with owner nbx-ssh and mode 0600. Never overwrite a populated trust store.

OpenSSH [accept-new](https://man.openbsd.org/ssh_config#StrictHostKeyChecking) automatically stores unfamiliar keys on first contact, including during dry runs. First contact trusts whichever machine responds, so enroll on a trusted network or preload verified keys before sending passwords. Changed keys are rejected. After enrollment you can switch host_key_policy to "yes" to require prior approval for new routers. If a router is replaced, verify the replacement fingerprint independently before removing only that router's old entry. Authentication or host key failures stop the current router until the next poll.

Continue with Verify and schedule below.

### Alternative key login with preverified hosts

```sh
install -m 640 -g nbx-ssh config.example.json /etc/nbx-ssh/config.json
install -m 600 -o nbx-ssh /secure/path/routeros_private_key /etc/nbx-ssh/id_routeros
install -m 640 -g nbx-ssh /secure/path/verified_known_hosts /etc/nbx-ssh/known_hosts
editor /etc/nbx-ssh/config.json
```

Replace both /secure/path placeholders with actual local files. The service needs a dedicated key usable noninteractively. Verify every host fingerprint independently before installing known_hosts. For nonstandard ports use [address]:port entries. The service ignores SSH client config and refuses unknown or changed keys.

For manual lists only, set server to the Zabbix receiver, host to the exact technical Zabbix **Host name**, address to the SSH destination and user to the RouterOS login. Each host can override user and SSH port. Workers limits simultaneous routers. Timeout applies to each SSH command in seconds. The example uses documentation addresses.

The example sends unencrypted data. Use a protected management network or configure PSK encryption before sending. For PSK add top-level fields "psk_identity" and "psk_file" with the matching identity and absolute path to the protected hex key file readable by nbx-ssh. Permit PSK connections from the host in Zabbix. Use separate configs for different keys. Restrict local access to the Debian collector because sender command arguments can expose inventory to local users.

## Automatic Zabbix discovery

Use [config.discovery.example.json](config.discovery.example.json) for automatic inventory. On each run the collector looks up **MikroTik SSH inventory by trapper** by technical template name and uses [host.get](https://www.zabbix.com/documentation/7.0/en/manual/api/reference/host/get) to select enabled linked hosts. Attach or unlink the template to change the next poll. No static router list is needed.

For a new installation complete the Debian and SSH setup above first. For 0.1.21 update only collector.py and the config. From the new collector directory as root run the following.

```sh
install -m 755 collector.py /opt/nbx-ssh/
if [ ! -e /etc/nbx-ssh/zabbix.token ]; then
    install -m 640 -g nbx-ssh /dev/null /etc/nbx-ssh/zabbix.token
fi
editor /etc/nbx-ssh/zabbix.token
editor /etc/nbx-ssh/config.json
```

Create a Zabbix API token for a user with read access to the template group and monitored host groups and permission to call template.get and host.get. Put only the token on one line in zabbix.token. Keep the SSH settings and Zabbix sender server and port. Remove hosts and add this property to the config.

```json
"discovery": {
  "url": "https://zabbix.example.org/api_jsonrpc.php",
  "token_file": "/etc/nbx-ssh/zabbix.token",
  "allowed_networks": ["192.0.2.0/24"]
}
```

Replace the example subnet with your management CIDRs and set the full HTTPS frontend API endpoint, including /zabbix if needed. Add ca_file inside discovery for a private CA certificate bundle. Debian must be able to reach the frontend as well as the sender receiver. Omitting allowed_networks permits all usable management IPs. Keep the restriction enabled with automatic SSH key enrollment and limit who can edit the selected hosts and template links.

For a dedicated management network with an HTTP-only frontend, set "url" to "http://zabbix.example.org/api_jsonrpc.php" and add "allow_http": true inside discovery. HTTP exposes the API token and allows tampering with SSH targets. Prefer HTTPS, especially when automatically accepting new router keys. The collector never falls back from HTTPS to HTTP.

Selection prefers the main SNMP interface, then main agent, then a single unambiguous IP. DNS-only selections, invalid addresses and ambiguous targets are skipped with a warning and a nonzero exit after other routers finish. Configure the host interface to poll by IP in Zabbix. The SSH port defaults to 22 independently of the SNMP port. For exceptions add a top-level property such as `"overrides": {"router-01": {"port": 2222, "user": "inventory2"}}` keyed by technical host name. Overrides also support password_file, identity and host_key_policy. They cannot add targets.

```sh
runuser -u nbx-ssh -- python3 /opt/nbx-ssh/collector.py /etc/nbx-ssh/config.json --list-hosts
```

This lists technical names and addresses without SSH or sender traffic. An empty selection polls nothing. API errors stop the run. Discovery takes priority over any leftover static hosts. Continue with a dry run below.

## Verify and schedule

```sh
runuser -u nbx-ssh -- python3 /opt/nbx-ssh/collector.py /etc/nbx-ssh/config.json --dry-run
systemctl daemon-reload
systemctl start nbx-ssh.service
journalctl -u nbx-ssh.service -n 60 --no-pager
systemctl enable --now nbx-ssh.timer
systemctl list-timers nbx-ssh.timer
```

Dry run reads routers and logs row counts without sending. Verify Latest data for mikrotik.ssh.bridges.json, ports, vlans, hosts and bonds. Extra hosts1 through hosts7 items can remain empty. Check a known trunk and access port against RouterOS. After inventory finishes, inspect NetBox interface VLANs, LAG assignments and **Zabbix Connector → Discovered Connections**. The page uses the most recent completed connection job. It can be empty after a failed run or when only individual device sync was used.

The timer waits five minutes after completion. Change OnUnitInactiveSec in the timer, reload systemd and restart nbx-ssh.timer to adjust. Ensure a full polling cycle including wait takes less than the configured maximum snapshot age (default 30 minutes). Split large fleets between configs and service instances as needed. To stop polling run `systemctl disable --now nbx-ssh.timer` and stop the service if running.

## Interpretation and troubleshooting

- VLAN filtering must be enabled. The importer uses current tagged and untagged lists, falling back to explicit configured ports when current fields are absent. It skips disabled and inactive ports. A single untagged VID must agree with PVID. PVID alone does not establish membership. VLANs apply to the bond when it is the bridge port. SSH adds tagged memberships and can change the native VLAN, bridge, mode and bond assignment. It never purges absent memberships or components. Review stale assignments manually.
- Bridge hosts show reachability. ARP enriches learned MACs with IPs. Neighbor reports depend on enabled discovery protocols. The interfaces item already includes RouterOS type for native NetBox tunnel detection. No extra permissions or key material are needed. The connector can create managed cables from explicit neighbor evidence or a unique peer MAC with fresh forwarding data on both ports and no common third-party MAC. Shared LAG MACs do not identify individual members. On Discovered Connections, choose Add cable beside a free physical interface, verify the remote device and interface, then select Create cable. NetBox cable creation permission is required. Cabled local interfaces are hidden. A cabled MAC owner remains a hint and cannot be selected as the destination. A MAC owner allows manual cable creation even without a reported neighbor. Verify preselected interfaces before saving. Logical ports must be replaced with physical ports. For a LAG, choose a free member. The enabled SSH hosts item suppresses legacy FDB cabling on that source, even after failed polling. Existing LLDP and other devices' discovery paths still operate independently.
- Firmware-specific bonding monitor-slaves output may be unavailable. Check the [RouterOS command reference](https://manual.mikrotik.com/docs/cli-reference/interface/bonding/monitor-slaves/). The collector reads one-shot text output for each enabled 802.3ad bond. If monitoring is unsupported, it logs a warning and sends an empty LACP error snapshot. Other inventory remains usable. SSH connection failures, sender failures and failures of other tables still return a nonzero status. The next timer run retries. For SSH failures check pinned keys, account permissions and JSON serialization. For sender failures check host name, receiver, allowed source, encryption and template propagation. See the [Zabbix 7 template format](https://www.zabbix.com/documentation/7.0/en/manual/xml_export_import/templates).
- Each item has a conservative 59000-byte JSON row budget. Learned MACs can span eight pages. Mixed or incomplete page sets are ignored. Oversize tables and failed commands send an invalidation when possible. If the receiver itself fails, the last successful value can still be used until the configured maximum snapshot age (default 30 minutes). Empty or expired SSH snapshots never request deletion. Keep all clocks synchronized.

## VLAN parent metadata

Version 0.1.47 reads /interface vlan in the existing interfaces SSH session. Install the updated collector.py under /opt/nbx-ssh and start nbx-ssh.service once. Verify that mikrotik.ssh.interfaces.json includes parent_interface and vlan_id for VLANs. The template, timer and credentials can stay as configured.

When RouterOS rejects both monitor-slaves commands with an expected-end error, the collector tries each enabled 802.3ad bond without once, allowing at most 10 seconds per SSH invocation. Only rows with complete partner MACs are accepted from the stream.

Version 0.1.47 collects VRRP name and parent in the interface session and includes the bonding MAC in the existing bonds item. The bounded monitor-slaves fallback uses the positional bond name without once. Check the inventory connection job at Debug level for VLAN paths and reciprocal LACP system IDs and keys.
