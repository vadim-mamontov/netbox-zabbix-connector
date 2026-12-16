from django.utils.translation import gettext_lazy as _
"""Build the selected host interface and host-level security settings."""
def agent_settings(data):
    kind = int(data.get('interface_type', '1'))
    if kind not in (1, 2, 3, 4):
        raise ValueError(_('Choose a valid agent type.'))
    defaults = {1: '10050', 2: '161', 3: '623', 4: '12345'}
    ip = data.get('ip', '').strip()
    dns = data.get('dns', '').strip()
    useip = int(data.get('useip', '1'))
    interface = {'type': kind, 'main': 1, 'useip': useip, 'ip': ip, 'dns': dns, 'port': data.get('agent_port', '').strip() or defaults[kind]}
    settings = {}
    if useip not in (0, 1):
        raise ValueError(_('Choose IP or DNS for the connection.'))
    if not (ip if useip else dns):
        raise ValueError(_('Select an IP address or enter a DNS name for the agent.'))
    if kind == 2:
        version = int(data.get('snmp_version', '2'))
        details = {'version': version, 'bulk': int(bool(data.get('snmp_bulk')))}
        if version in (1, 2):
            details['community'] = data.get('snmp_community', '{$SNMP_COMMUNITY}')
        elif version == 3:
            level = int(data.get('snmp_securitylevel', '0'))
            details.update(contextname=data.get('snmp_contextname', ''), securityname=data.get('snmp_securityname', ''), securitylevel=level)
            if level >= 1:
                details.update(authprotocol=int(data.get('snmp_authprotocol', '0')), authpassphrase=data.get('snmp_authpassphrase', ''))
            if level == 2:
                details.update(privprotocol=int(data.get('snmp_privprotocol', '0')), privpassphrase=data.get('snmp_privpassphrase', ''))
        else:
            raise ValueError(_('Choose a valid SNMP version.'))
        if version in (2, 3):
            details['max_repetitions'] = int(data.get('snmp_max_repetitions', '10'))
        interface['details'] = details
    elif kind == 3:
        settings.update(ipmi_authtype=int(data.get('ipmi_authtype', '-1')), ipmi_privilege=int(data.get('ipmi_privilege', '2')), ipmi_username=data.get('ipmi_username', ''), ipmi_password=data.get('ipmi_password', ''))
    elif kind == 1:
        connect = int(data.get('tls_connect', '1'))
        accept = sum(int(value) for value in data.getlist('tls_accept')) or 1
        settings.update(tls_connect=connect, tls_accept=accept)
        if connect == 2 or accept & 2:
            settings.update(tls_psk_identity=data.get('tls_psk_identity', ''), tls_psk=data.get('tls_psk', ''))
        if connect == 4 or accept & 4:
            settings.update(tls_issuer=data.get('tls_issuer', ''), tls_subject=data.get('tls_subject', ''))
    return [interface], settings
