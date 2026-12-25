#!/usr/bin/env python3
"""Read RouterOS over pinned OpenSSH sessions and push independent snapshots."""
import argparse
import http.client
import ipaddress
import ssl
from urllib.parse import urlsplit
import concurrent.futures
import json
import logging
import os
import re
import subprocess
import time
import uuid

TABLES = {
    'bridges': ('interface bridge', 'name vlan-filtering disabled'),
    'ports': ('interface bridge port', 'interface bridge pvid frame-types inactive disabled'),
    'vlans': ('interface bridge vlan', 'bridge vlan-ids tagged untagged current-tagged current-untagged disabled'),
    'hosts': ('interface bridge host', 'bridge mac-address on-interface vid local invalid'),
    'bonds': ('interface bonding', 'name mode slaves disabled mac-address'),
    'neighbors': ('ip neighbor', 'interface interface-name identity mac-address discovered-by'),
    'arp': ('ip arp', 'interface address mac-address'),
    'interfaces': ('interface', 'name type mac-address actual-mtu disabled'),
    'addresses': ('ip address', 'address interface disabled invalid'),
    'hardware': ('system routerboard', 'model serial-number'),
}
PREFIX = 'mikrotik.ssh.'
LIMIT = 59000


def encode(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=True)


def parse_lacp(lines):
    text = ' '.join(line.strip() for line in lines)
    rows = []
    for block in re.split(r'(?<!\S)port=', text)[1:]:
        row = {}
        for key, quoted, bare in re.findall(r'([\w-]+)=(?:"([^"]*)"|(\S+))', 'port=' + block):
            if key in ('port', 'key', 'flags', 'partner-sys-id', 'partner-sys-priority',
                       'partner-key', 'partner-flags', 'partner-port-num', 'partner-port'):
                row[key] = quoted or bare
        if row.get('port') and ('key' in row or 'partner-sys-id' in row):
            rows.append(row)
    if not rows:
        raise ValueError('No recognizable monitor-slaves rows')
    return rows


def monitor_legacy(cmd, timeout):
    """Read one bounded sample from a monitor that may stream indefinitely."""
    try:
        output = subprocess.run(cmd,timeout=min(timeout,10),capture_output=True,check=True).stdout
    except subprocess.TimeoutExpired as exc:
        if not exc.stdout:
            raise
        output = exc.stdout
    if isinstance(output,bytes):
        output = output.decode('utf8',errors='replace')
    text = re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]', ' ',output)
    error = re.search(r'(?im)^.*(?:expected end|syntax error|bad command|failure:|not enough permissions).*$',text)
    if error:
        raise ValueError('monitor-slaves without once: ' + error[0].strip()[:120])
    rows = parse_lacp(text.splitlines())
    # Repeated refreshes can duplicate a port or end halfway through a row.
    complete = {}
    for row in rows:
        if re.fullmatch(r'(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}', row.get('partner-sys-id','')):
            complete[row['port']] = row
    if not complete:
        raise ValueError('No complete partner MAC in monitor-slaves output without once')
    return list(complete.values())


def read(host, cfg, table, *, named_bond=False, legacy_bond=None):
    if table == 'lacp':
        # monitor-slaves is an interactive monitor on some RouterOS releases.
        # Select one enabled bond per invocation and consume its one-shot text.
        script = (':foreach b in=[/interface bonding find where mode="802.3ad" and disabled=no] do={'
                  ':local n [/interface bonding get $b name]; '
                  '/interface bonding monitor-slaves $n once}; :put "NBX_END"')
        if named_bond:
            script = script.replace('monitor-slaves $n', 'monitor-slaves bond=$n')
    else:
        menu, fields = TABLES[table]
        query = '/' + menu + ' print as-value'
        script = (':foreach r in [' + query + '] do={:put [:serialize to=json value=$r '
                  'options=json.no-string-conversion]}; ')
        if table == 'interfaces':
            # Keep VLAN and VRRP parents in the existing interfaces item.
            script += (':put "NBX_VLANS"; :foreach v in [/interface vlan print as-value] do={'
                       ':put [:serialize to=json value=$v options=json.no-string-conversion]}; '
                       ':foreach i in=[/interface vrrp find] do={'
                       ':local n [/interface vrrp get $i name]; :local p [/interface vrrp get $i interface]; '
                       ':put [:serialize to=json value={"name"=$n;"interface"=$p} options=json.no-string-conversion]}; ')
        script += ':put "NBX_END"'
    if table == 'hardware':
        script = ':put [:serialize to=json value=[' + query + '] options=json.no-string-conversion]; :put "NBX_END"'
    if table == 'lacp' and legacy_bond is not None:
        # Hex escapes keep quotes, dollar signs and spaces inside a RouterOS string.
        name = ''.join(f'\\{byte:02X}' for byte in legacy_bond.encode('utf8'))
        script = f'/interface bonding monitor-slaves "{name}"'
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.:%_-]*', host['address']):
        raise ValueError('Invalid SSH destination')
    settings = host if 'identity' in host or 'password_file' in host else cfg
    password_file = settings.get('password_file')
    if bool(password_file) == bool(settings.get('identity')):
        raise ValueError('Set exactly one of identity or password_file')
    policy = host.get('host_key_policy', cfg.get('host_key_policy', 'yes'))
    if policy not in ('yes', 'accept-new'):
        raise ValueError('host_key_policy must be yes or accept-new')
    known = cfg['known_hosts']
    if policy == 'accept-new':
        with open(known, 'ab'):
            pass
        if not os.path.isfile(known):
            raise ValueError('known_hosts must be a writable regular file')
    cmd = ['ssh', '-F', '/dev/null', '-T', '-o', 'IdentitiesOnly=yes',
           '-o', 'StrictHostKeyChecking=' + policy, '-o', 'ConnectTimeout=8',
           '-o', 'UserKnownHostsFile=' + known]
    if password_file:
        cmd = ['sshpass', '-f', password_file] + cmd + [
            '-o', 'PreferredAuthentications=password', '-o', 'NumberOfPasswordPrompts=1',
            '-o', 'PubkeyAuthentication=no', '-o', 'BatchMode=no']
    else:
        cmd.extend(['-o', 'BatchMode=yes', '-i', settings['identity']])
    cmd.extend(['-l', host.get('user') or cfg['user'], '-p', str(host.get('port', 22)),
                host['address'], script])
    if table == 'lacp' and legacy_bond is not None:
        return monitor_legacy(cmd,cfg.get('timeout',35))
    lines = subprocess.run(cmd, timeout=cfg.get('timeout', 35), check=True,
                           capture_output=True, encoding='utf8').stdout.strip().splitlines()
    if not lines or lines[-1].strip() != 'NBX_END':
        if table == 'lacp':
            detail = next((line.strip()[:160] for line in lines if re.search(
                r'bad command|syntax error|expected end|failure:|invalid value|not enough permissions', line, re.I)), '')
            raise ValueError('monitor-slaves did not complete. ' + detail)
        raise ValueError('Missing RouterOS completion marker')
    lines.pop()
    if table == 'lacp':
        for line in lines:
            if re.search(r'bad command|syntax error|expected end|failure:|invalid value|not enough permissions',line,re.I):
                raise ValueError('monitor-slaves: ' + line.strip()[:120])
        return parse_lacp(lines)
    vlan_parents = {}
    if table == 'interfaces' and 'NBX_VLANS' in lines:
        marker = lines.index('NBX_VLANS')
        for line in lines[marker+1:]:
            if not line.strip():
                continue
            vlan = json.loads(line)
            if isinstance(vlan,dict) and vlan.get('name') and vlan.get('interface'):
                vlan_parents[vlan['name']] = {'parent_interface':vlan['interface'], 'vlan_id':vlan.get('vlan-id')}
        lines = lines[:marker]
    rows = []
    for line in lines:
        if not line.strip():
            continue
        value = json.loads(line)
        for row in value if isinstance(value, list) else [value]:
            if not isinstance(row, dict):
                raise ValueError('Unexpected RouterOS row')
            if fields:
                row = {k: row[k] for k in fields.split() if k in row}
            if table == 'interfaces' and row.get('name') in vlan_parents:
                row.update(vlan_parents[row['name']])
            if table == 'hosts' and any(str(row.get(k)).lower() in ('true','yes','1') for k in ('local','invalid')):
                continue
            if row:
                rows.append(row)
    return rows


def parts(table, rows):
    pages, size = [[]], 0
    for row in rows:
        n = len(encode(row)) + 1
        if size + n > LIMIT:
            pages.append([])
            size = 0
        pages[-1].append(row)
        size += n
    if len(pages) > (8 if table == 'hosts' else 1) or size > LIMIT:
        raise ValueError('Table exceeds trapper capacity')
    run = uuid.uuid4().hex
    for i in reversed(range(len(pages))):
        yield table + (str(i) if i else ''), dict(schema_version=1, rows=pages[i],
            row_count=len(pages[i]), batch=run, pages=len(pages), coverage='ssh_observed')


def send(cfg, host, table, value):
    cmd = ['zabbix_sender', '-z', cfg['server'], '-p', str(cfg.get('port', 10051)),
           '-s', host['host'], '-k', PREFIX + table + '.json', '-o', encode(value)]
    if cfg.get('psk_file'):
        cmd.extend(['--tls-connect', 'psk', '--tls-psk-identity', cfg['psk_identity'],
                    '--tls-psk-file', cfg['psk_file']])
    result = subprocess.run(cmd, timeout=25, capture_output=True)
    if result.returncode:
        raise ValueError('Sender failed or item rejected, exit %s' % result.returncode)


def poll(cfg, host, dry):
    failed = []
    bonds = []
    for table in [*TABLES, 'lacp']:
        try:
            if table == 'lacp':
                enabled = [b for b in bonds if b.get('mode') == '802.3ad' and
                           str(b.get('disabled')).lower() not in ('yes','true','1')]
                try:
                    if not enabled:
                        rows = []
                    else:
                        try:
                            rows = read(host, cfg, table)
                        except ValueError as first:
                            logging.debug('%s positional LACP monitor failed: %s; trying bond=', host['host'], first)
                            try:
                                rows = read(host, cfg, table, named_bond=True)
                            except ValueError as second:
                                if 'expected end of command' not in str(second).lower() or not all(
                                        b.get('name') for b in enabled):
                                    raise
                                logging.info('%s trying bounded monitor-slaves without once',host['host'])
                                rows = [r for bond in enabled for r in read(
                                    host,cfg,table,legacy_bond=bond['name'])]
                except (ValueError, subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
                    if isinstance(exc, subprocess.CalledProcessError) and exc.returncode in (5, 6, 7, 255):
                        raise
                    if isinstance(exc,subprocess.TimeoutExpired):
                        detail = f'monitor-slaves timed out after {exc.timeout}s'
                    elif isinstance(exc,subprocess.CalledProcessError):
                        detail = f'monitor-slaves SSH exit {exc.returncode}'
                    else:
                        detail = ' '.join(str(exc).split())[:160]
                    logging.warning('%s optional LACP unavailable: %s',host['host'],detail)
                    if not dry:
                        send(cfg, host, table, {'rows': [], 'error': 'LACP unavailable: ' + detail})
                    continue
            else:
                rows = read(host, cfg, table)
            if table == 'bonds':
                bonds = rows
            for key, payload in parts(table, rows):
                if not dry:
                    send(cfg, host, key, payload)
            logging.info('%s %s rows=%s', host['host'], table, len(rows))
        except Exception as exc:
            failed.append(table)
            logging.error('%s %s %s', host['host'], table, str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
            if isinstance(exc, subprocess.CalledProcessError) and exc.returncode in (5, 6, 7, 255):
                logging.error('%s SSH failed (exit %s), check credentials, connectivity and known_hosts. Stopping this router.',
                              host['host'], exc.returncode)
                return True
            if not dry:
                try:
                    send(cfg, host, table, {'rows': [], 'error': type(exc).__name__})
                except Exception:
                    logging.error('%s failed to invalidate %s', host['host'], table)
    return bool(failed)


TEMPLATE = 'MikroTik SSH inventory by trapper'


def api(settings, method, params):
    try:
        url = urlsplit(settings.get('url', ''))
        port = url.port
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
                or url.query or url.fragment or port == 0 or not url.path):
            raise ValueError
    except (TypeError, ValueError, AttributeError):
        raise RuntimeError('discovery.url must be an HTTP or HTTPS API endpoint such as https://zabbix.example.org/api_jsonrpc.php without credentials or query parameters') from None
    if url.scheme == 'http' and settings.get('allow_http') is not True:
        raise RuntimeError('discovery.url uses HTTP. Set discovery.allow_http to true to allow an unencrypted API token')
    try:
        with open(settings['token_file'], encoding='ascii') as stream:
            token = stream.read().strip()
    except (KeyError, OSError, TypeError, ValueError):
        raise RuntimeError('Cannot read discovery.token_file. Check the path, encoding and nbx-ssh permissions') from None
    if not token or any(ch.isspace() for ch in token):
        raise RuntimeError('discovery.token_file must contain just the Zabbix API token on one line')
    timeout = settings.get('timeout', 20)
    if url.scheme == 'http':
        logging.warning('Zabbix discovery uses HTTP. The API token and discovery results are unencrypted.')
        conn = http.client.HTTPConnection(url.hostname, port, timeout=timeout)
    else:
        try:
            context = ssl.create_default_context(cafile=settings.get('ca_file'))
        except (OSError, TypeError, ValueError):
            raise RuntimeError('Cannot load discovery.ca_file. Check the PEM certificate and permissions') from None
        conn = http.client.HTTPSConnection(url.hostname, port, timeout=timeout, context=context)
    try:
        conn.request('POST', url.path, encode(dict(jsonrpc='2.0', id=1, method=method, params=params)),
                     {'Content-Type': 'application/json-rpc', 'Authorization': 'Bearer ' + token})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f'{method} HTTP {response.status}')
        try:
            data = json.load(response)
        except ValueError:
            raise RuntimeError('Zabbix returned invalid JSON. Check discovery.url and reverse proxy routing') from None
        if not isinstance(data, dict) or 'error' in data or not isinstance(data.get('result'), list):
            raise RuntimeError(f'{method} failed, check API token, role and permissions')
        return data['result']
    except ssl.SSLCertVerificationError:
        raise RuntimeError('HTTPS certificate verification failed. Check the hostname and discovery.ca_file') from None
    finally:
        conn.close()


def management_ip(interfaces):
    # Main SNMP, main agent, then a single unambiguous remaining address.
    for kind in ('2', '1', None):
        choices = [i for i in interfaces if kind is None or
                   (str(i['type']) == kind and str(i['main']) == '1')]
        if not choices:
            continue
        if any(str(i['useip']) != '1' for i in choices):
            raise ValueError('DNS polling interface has no authoritative IP')
        ips = {ipaddress.ip_address(i['ip']) for i in choices}
        if len(ips) != 1:
            raise ValueError('ambiguous polling addresses')
        ip = ips.pop()
        if ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_link_local:
            raise ValueError('invalid management address')
        return ip
    raise ValueError('no host interfaces')


def discover(cfg):
    settings = cfg['discovery']
    if not isinstance(settings, dict):
        raise RuntimeError('discovery must be a JSON object')
    entries = settings.get('allowed_networks', [])
    if not isinstance(entries, list):
        raise RuntimeError('discovery.allowed_networks must be a JSON array of CIDR strings')
    networks = []
    for index, entry in enumerate(entries):
        try:
            if not isinstance(entry, str):
                raise ValueError
            networks.append(ipaddress.ip_network(entry.strip()))
        except ValueError:
            raise RuntimeError(f'discovery.allowed_networks[{index}] must be a valid network address, e.g. 192.0.2.0/24 or a single IP with /32') from None
    templates = api(settings, 'template.get', {'output': ['templateid'], 'filter': {'host': [TEMPLATE]}})
    if len(templates) != 1:
        raise RuntimeError('Check template name and API visibility for ' + TEMPLATE)
    rows = api(settings, 'host.get', {
        'templateids': [templates[0]['templateid']], 'filter': {'status': 0},
        'output': ['host', 'status'], 'selectInterfaces': ['main', 'type', 'useip', 'ip']})
    hosts = []
    skipped = 0
    for row in rows:
        if str(row['status']) != '0':
            continue
        name = row['host']
        try:
            address = management_ip(row['interfaces'])
            if networks and not any(address in n for n in networks):
                raise ValueError('outside allowed management networks')
        except ValueError as exc:
            logging.warning('Skipping %s: %s', name, exc)
            skipped += 1
            continue
        override = cfg.get('overrides', {}).get(name, {})
        if set(override) - {'user', 'port', 'identity', 'password_file', 'host_key_policy'}:
            raise RuntimeError('Unsupported SSH override for ' + name)
        hosts.append(dict(override, host=name, address=str(address)))
    logging.info('Zabbix discovery selected %d routers, skipped %d', len(hosts), skipped)
    return hosts, skipped


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('config')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--list-hosts', action='store_true', help='List targets without SSH or sender')
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        with open(args.config, encoding='utf-8-sig') as f:
            config = json.load(f)
    except json.JSONDecodeError as exc:
        parser.error(f'Invalid config JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}')
    skipped = 0
    if 'discovery' in config:
        try:
            hosts, skipped = discover(config)
        except Exception as exc:
            logging.error('Zabbix discovery failed: %s', str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
            raise SystemExit(1)
    else:
        hosts = config['hosts']
        if not hosts:
            parser.error('Specify hosts or configure discovery')
    if len({h['host'] for h in hosts}) != len(hosts):
        parser.error('Duplicate technical host names')
    if args.list_hosts:
        for h in hosts:
            print(h['host'], h['address'])
        raise SystemExit(int(bool(skipped)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=config.get('workers', 4)) as pool:
        errors = list(pool.map(lambda h: poll(config, h, args.dry_run), hosts))
    raise SystemExit(int(bool(skipped) or any(errors)))
