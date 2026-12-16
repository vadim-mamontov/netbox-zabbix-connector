# Bulk synchronization

[Русский](ru/bulk_synchronization.md) · [Українська](uk/bulk_synchronization.md)

Open **Zabbix Connector → Sync to Zabbix** or **Sync from Zabbix**.

## Select sources

Choose the Zabbix server and apply the table filters. Check individual sources or use the header checkbox to select all sources matching the current filters. The parameter button is available above and below the table.

Selections are snapshots of the filtered source IDs. Changing the filters before opening the parameter table changes the available selection. The parameter selection expires after one hour.

## Review parameters

Each row has an apply checkbox, a proposed action and editable target. Match suggestions use normalized names, interface IPs and serial numbers from Zabbix inventory. Existing permanent links take priority. ICMP templates, polling items and dependent-host tags distinguish suggested dependent hosts from main hosts. Review suggestions when names or IPs are shared.

The **+ Additional parameters** section expands the row settings.

### Sync to Zabbix

Choose an existing main host and dependent ICMP hosts, or create a new host. Creation provides the same agent connection, SNMP, IPMI, encryption, template and host-group settings as the device tab. Device name and primary IP are prefilled. Select interface/IP pairs to create dependent ICMP hosts in either Link or Create mode. In Link mode, new ICMP hosts inherit the main host’s groups and use the ICMP Ping template.

Removing a dependent selection unlinks it. The optional **Delete removed dependent hosts from Zabbix** checkbox requires confirmation before the batch is submitted.

### Sync from Zabbix

Choose an existing NetBox device, link an ICMP host as a dependent, or create a new NetBox device. New devices require a site, device role and device type; available reference values are prefilled for review. The source name and inventory serial number are prefilled. Main-host interface IPs are imported onto new interfaces and a primary IP is assigned. An address already assigned elsewhere causes a row error instead of being reassigned.

When a selected ICMP host corresponds to another selected main host, its target can be **Device imported from: …**. Main rows are applied first, so the dependent can use the newly created device. If that parent is unchecked or fails, the dependent row reports an error.

## Apply and retry

The Apply button is available above and below the parameter table. Only checked rows are validated and applied. Each successful row shows its result and becomes unchecked. Failed rows retain errors for correction; successful rows remain applied. Password fields must be reentered after validation errors.

A receipt in the current session prevents applying an already successful row again when the same selection is resubmitted. Signed selections bind the source IDs, direction, user and server. Access to sources and targets is checked again at apply time.

Remote host creation is cleaned up if its local link cannot be saved. If remote cleanup also fails, the row lists the host IDs that need review before retrying.

## Sample validation

`contrib/check_bulk_sample.py` exercises both flows through NetBox's Django request client against the sample Zabbix API. It creates uniquely named fixtures and removes them in a cleanup block. Run it only against a sample deployment with a site, device role, device type, the ICMP Ping template and an administrator account.

Dependent hosts are tagged in Zabbix with 
etbox_host_type=dependent_icmp`, 
etbox_parent_hostid=<main host ID>` and 
etbox_device_id=<device ID>`. Existing unrelated tags are retained when these markers are applied.
