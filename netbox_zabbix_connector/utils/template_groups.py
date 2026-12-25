"""Template group choices and UI membership, never expanded during save."""
import logging


def catalog(api, templates):
    groups = {}
    members = {}
    for template in templates:
        for group in template.get('templategroups', []):
            key = str(group['groupid'])
            groups[key] = group['name']
            members.setdefault(key, []).append(str(template['templateid']))
    try:
        for group in api.templategroup.get(output=['groupid', 'name']):
            groups[str(group['groupid'])] = group['name']
    except Exception:
        logging.getLogger(__name__).warning('Cannot list all Zabbix template groups. Check templategroup.get permissions.', exc_info=True)
    return sorted(groups.items(), key=lambda pair: pair[1].casefold()), members


def add_missing(api, hostid, selected):
    ids = list(dict.fromkeys(map(str, selected)))
    if not ids:
        return []
    rows = api.host.get(hostids=[str(hostid)], output=['hostid'], selectParentTemplates=['templateid'])
    if len(rows) != 1 or 'parentTemplates' not in rows[0]:
        raise ValueError('Cannot read the current templates for the selected Zabbix host.')
    current = {str(t['templateid']) for t in rows[0]['parentTemplates']}
    missing = [i for i in ids if i not in current]
    if missing:
        api.host.massadd(hosts=[{'hostid': str(hostid)}], templates=[{'templateid': i} for i in missing])
    return missing

def add_host_groups(api, hostid, selected):
    if not selected:
        return []
    rows = api.host.get(hostids=[str(hostid)], output=['hostid'], selectHostGroups=['groupid'])
    if len(rows) != 1 or 'hostgroups' not in rows[0]:
        raise ValueError('Cannot read host groups for the selected Zabbix host.')
    current = {str(g['groupid']) for g in rows[0]['hostgroups']}
    missing = [g for g in dict.fromkeys(map(str, selected)) if g not in current]
    if missing:
        api.host.massadd(hosts=[{'hostid': str(hostid)}], groups=[{'groupid': g} for g in missing])
    return missing
