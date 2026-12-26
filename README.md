# NetBox Zabbix Connector

Release **0.1.51**, forked from [nbxSync](https://github.com/OpensourceICTSolutions/nbxsync). Targets NetBox **4.7.x**. Use the bundled wheel or source archive.

[Debian MikroTik SSH collector and Zabbix trapper setup](collector/README.md)

## Features

- Link NetBox devices to existing Zabbix hosts or create hosts, with dependent ICMP hosts and distinguishing tags.
- Bulk Sync to Zabbix and Sync from Zabbix, plus Zabbix Stats on devices.
- Scheduled inventory import preserving device names, with vendor/model, serial, interfaces, configured IPv4 addresses and MACs.
- v2 ENTITY-MIB hardware import: replaceable modules/PSUs with vendor/model become installed Modules; other hardware becomes Inventory Items.
- Console/power connector candidates marked for physical verification, and attached or unambiguous stack-inferred LAG membership.
- Configurable scheduler check interval and menu-controlled inventory run interval.

## Documentation

Read the [plugin goals, workflow and user manual](docs/user_manual.md) for setup, linking, bulk import, inventory settings, templates, parallel jobs, Change Log and troubleshooting.

## Install and test

Follow [Docker and Debian venv installation instructions](docs/installation.md). They cover package installation, configuration, migration, static files, workers, Zabbix setup, first-run checks and upgrades. See [release notes](RELEASE.md) and [bulk workflow guide](docs/bulk_synchronization.md).

The [combined Zabbix 7.0 v2 inventory template](zabbix_templates/combined-snmp-inventory-zabbix-7.0-v2.yaml) is included. Import it into Zabbix, link the relevant collection templates and wait for current JSON snapshots before testing inventory synchronization.

## Operational limits

Each healthy populated JSON table reconciles its own tracked records and can remove its stale components. Missing, empty or failed tables preserve their records. See [connection discovery](docs/logical_connections.md) for managed cables, LAGs, native VPN tunnels and logging. Connector candidates require physical verification. FDB MAC matches can reflect downstream topology; review imported cables. Unknown/ambiguous LAG membership is skipped. SNMP visibility and hardware details vary by model and access policy.

Inventory defaults to enabled with a 60-minute run interval. The scheduler check interval defaults to one minute and is configured with `inventory_scheduler_interval_minutes` under the plugin's `PLUGINS_CONFIG` entry. The installation guide disables inherited outbound host synchronization for initial testing.

## Build from source

With Python packaging tools installed:

```bash
python -m build
```

## License and upstream attribution

This project is a modified fork of [nbxSync](https://github.com/OpensourceICTSolutions/nbxsync), originally developed by **Opensource ICT Solutions and the nbxSync contributors**. It is an independent project and is not an official nbxSync release.

The original [GNU Affero General Public License, version 3](LICENSE) is preserved. The fork is distributed under that same license. See [NOTICE](NOTICE) for the upstream revision, modification date and summary of changes.

The corresponding source for this fork, including build files, templates and documentation, is available in [this repository](https://github.com/vadim-mamontov/netbox-zabbix-connector). When deploying a modified version for users over a network, provide those users access to the corresponding source of the version they run, as described in section 13 of the license.

For existing installations, follow [upgrade instructions](docs/upgrade.md) before installing 0.1.47.

## Languages

The interface follows the user’s NetBox language preference (English, Russian, Ukrainian).

- [Русское руководство](docs/ru/user_manual.md) · [Установка](docs/ru/installation.md) · [Обновление](docs/ru/upgrade.md)
- [Український посібник](docs/uk/user_manual.md) · [Встановлення](docs/uk/installation.md) · [Оновлення](docs/uk/upgrade.md)


[Logical connection storage and map queries](docs/logical_connections.md)
