"""Compile Django PO catalogs without a system gettext dependency.

Run after editing translations: python contrib/compile_translations.py
GNU msgfmt / Django compilemessages can also compile these standard catalogs.
"""
import ast
import gettext
import re
import struct
from pathlib import Path


def compile_catalog(path):
    messages = {}
    msgid = msgstr = None
    section = None
    fuzzy = False

    def flush():
        if msgid is not None and msgstr is not None and not fuzzy:
            source = set(re.findall(r'%\([^)]+\)[sd]', msgid))
            target = set(re.findall(r'%\([^)]+\)[sd]', msgstr))
            if source != target:
                raise ValueError(f'{path}: placeholder mismatch: {msgid}')
            messages[msgid] = msgstr

    for line in path.read_text(encoding='utf-8').splitlines() + ['']:
        if not line.strip():
            flush()
            msgid = msgstr = section = None
            fuzzy = False
        elif line.startswith('#,') and 'fuzzy' in line:
            fuzzy = True
        elif line.startswith('msgid '):
            msgid = ast.literal_eval(line[6:])
            section = 'id'
        elif line.startswith('msgstr '):
            msgstr = ast.literal_eval(line[7:])
            section = 'str'
        elif line.startswith('"'):
            if section == 'id':
                msgid += ast.literal_eval(line)
            elif section == 'str':
                msgstr += ast.literal_eval(line)
        elif line.startswith(('msgctxt', 'msgid_plural', 'msgstr[')):
            raise ValueError('Use Django compilemessages for contextual/plural entries.')

    keys = sorted(messages)
    originals = [key.encode('utf-8') for key in keys]
    translations = [messages[key].encode('utf-8') for key in keys]
    start = 28 + 16 * len(keys)
    original_table = []
    translated_table = []
    data = b''
    for values, table in ((originals, original_table), (translations, translated_table)):
        for value in values:
            table.append((len(value), start + len(data)))
            data += value + b'\0'
    header = struct.pack('<7I', 0x950412DE, 0, len(keys), 28, 28 + len(keys) * 8, 0, 0)
    tables = b''.join(struct.pack('<2I', *entry) for entry in original_table + translated_table)
    destination = path.with_suffix('.mo')
    destination.write_bytes(header + tables + data)
    with destination.open('rb') as handle:
        catalog = gettext.GNUTranslations(handle)
    for key in keys:
        if key and catalog.gettext(key) != messages[key]:
            raise ValueError(f'Failed roundtrip: {key}')
    print(f'{destination}: {len(keys) - 1} translations verified')


if __name__ == '__main__':
    for path in (Path(__file__).resolve().parents[1] / 'netbox_zabbix_connector' / 'locale').glob('*/LC_MESSAGES/django.po'):
        compile_catalog(path)
