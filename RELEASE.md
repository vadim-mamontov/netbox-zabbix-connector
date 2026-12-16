# NetBox Zabbix Connector 0.1.19 — testing release

Testing build for NetBox 4.7.x, validated on NetBox 4.7.6 with Zabbix 7.0.32. Install the supplied wheel; this build is not published to PyPI.

This release adds Russian and Ukrainian interface translations that follow NetBox's per-user language preference. Menus, device tabs, forms, help text, confirmations, dynamic searches and bulk-page controls are localized. English remains the source language. Object names, Zabbix template names, technical identifiers and external API responses retain their original values. Detailed background diagnostic logs may remain English.

The wheel includes editable Django PO catalogs and compiled MO catalogs. Deployment does not require gettext or a separate plugin language setting. No schema migration is added after 0017_import_defaults.

Translated documentation is included under docs/ru and docs/uk: user manual, Docker/Debian installation, upgrade/parallel workers and bulk synchronization. English remains available with links between languages.

Existing capabilities include permanent main/dependent host links, bulk import in both directions, monitoring statistics, independent per-device inventory jobs, guarded per-table reconciliation, device Change Log, polling primary IP, physical LLDP/FDB connections and optional RouterOS bridge VLAN collection. The current Zabbix 7.0 combined YAML is included.

Validation: all 84 plugin templates compile; authenticated NetBox request checks pass after saving Russian, Ukrainian and English language preferences, including menu, forms, device linking, both bulk selection pages, bulk parameters, settings and dynamic search text. Translation catalogs compile and round-trip through Python gettext. Portable wheel contents are checked for both languages.

Use docs/installation.md for a new installation and docs/upgrade.md for an existing one. Keep web and all worker instances on the same package/configuration. This bundle contains no sample-server credentials or API tokens. Dependency downloads need network access or an offline wheelhouse.

Physical connector candidates require verification. SNMP visibility varies by device/model; verify inventory and cables on a small test group before wider use.
