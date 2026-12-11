"""Resolve sampled PC/LR via the matching ARM64 Mach-O and LC_FUNCTION_STARTS."""
import argparse
import bisect
import json
import re
import subprocess
import uuid
from pathlib import Path

DSC = Path('/Volumes/CrystalUpdate22H374.J171J172SystemCryptex/System/Library/Caches/com.apple.dyld/dyld_shared_cache_arm64')
PREFS = Path('/Volumes/CrystalUpdate22H374.J171J172OS/Applications/Preferences.app/Preferences')

def tool(*args):
    result = subprocess.run(['ipsw', '--no-color', *map(str, args)], capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or 'ipsw execution failed')
    return result.stdout

def layout(raw):
    loads = raw['loads']
    header, = [x['addr'] for x in loads if x.get('name') == '__TEXT' and x.get('load_cmd') == 'LC_SEGMENT_64']
    ident, = [str(uuid.UUID(x['uuid'])).upper() for x in loads if x['load_cmd'] == 'LC_UUID']
    sections = []
    for segment in loads:
        if 'x' not in segment.get('prot', ''):
            continue
        for s in segment.get('sections', []):
            if s['name'] == '__text':
                sections.append((s['addr'], s['addr'] + s['size']))
    return ident, header, sections

def labels(raw):
    starts, names = set(), {}
    for line in raw.splitlines():
        line = line.strip()
        if re.fullmatch(r'0x[\da-f]+', line, flags=re.I):
            starts.add(int(line, 16))
        else:
            m = re.match(r'(0x[\da-f]+):\s+\([^,()]+,__text\)[^\t]*\t([^\t]+)', line, flags=re.I)
            if m:
                names.setdefault(int(m[1], 16), set()).add(m[2].strip())
    return sorted(starts), names

def locate(address, sections, starts, names):
    region = next(((lo, hi) for lo, hi in sections if lo <= address < hi), None)
    if region is None:
        return {'status': 'outside-__text'}
    i = bisect.bisect_right(starts, address)
    if not i or starts[i-1] < region[0]:
        return {'status': 'no-function-start'}
    start = starts[i-1]
    end = min(region[1], starts[i] if i < len(starts) else region[1])
    result = dict(start_address=hex(start), next_start_or_section_end=hex(end),
                  byte_offset_in_interval=address-start, names=sorted(names.get(start, ())))
    result['status'] = 'named-function-start-interval' if result['names'] else 'unnamed-function-start-interval'
    return result

def sample(text):
    try:
        reg, ident, raw = text.split(':')
        ident = str(uuid.UUID(ident)).upper()
        if reg.lower() not in ('pc', 'lr') or re.fullmatch(r'(?:0[xX])?[0-9A-Fa-f]{1,8}', raw) is None:
            raise ValueError(text)
        return (reg.upper(), ident, int(raw,16))
    except ValueError:
        raise argparse.ArgumentTypeError('expected PC:UUID:hex_uint32 or LR:UUID:hex_uint32') from None

def resolve(dsc, binaries, queries):
    wanted = {ident for _, ident, _ in queries}
    candidates = {}
    if dsc is not None:
        for row in json.loads(tool('dyld','info','-lj',dsc))['dylibs']:
            ident = row['uuid'].upper()
            if ident not in wanted:
                continue
            cmd = ('dyld','macho',dsc,row['name'])
            if ident in candidates and candidates[ident][0] != row['load_address']:
                raise ValueError('ambiguous UUID at multiple cache addresses')
            candidates[ident] = (row['load_address'],cmd,row['name'])
    data = {}
    for path in binaries:
        cmd = ('macho','info',path)
        ident, base, sections = layout(json.loads(tool(*cmd,'-j')))
        if ident in wanted and ident not in candidates:
            candidates[ident] = (base,cmd,str(path))
    for ident, (index_base,cmd,path) in candidates.items():
        actual, base, sections = layout(json.loads(tool(*cmd,'-j')))
        if (actual, base) != (ident,index_base):
            raise ValueError(f'image UUID/base mismatch: {path}')
        starts, names = labels(tool(*cmd,'-fn'))
        data[ident] = (path,base,sections,starts,names)
    output = []
    for reg, ident, offset in queries:
        row = dict(register=reg, address_role='return address' if reg=='LR' else 'sampled PC',
                   uuid=ident, image_offset=hex(offset), status='unknown-image-uuid')
        if ident in data:
            path,base,sections,starts,names = data[ident]
            address = base + offset
            row.update(image=path, unslid_address=hex(address))
            row.update(locate(address,sections,starts,names))
        output.append(row)
    return output

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--dsc', type=Path, default=DSC)
    ap.add_argument('--no-dsc', action='store_true')
    ap.add_argument('--macho', type=Path, action='append', default=[])
    ap.add_argument('samples', type=sample, nargs='+')
    args = ap.parse_args()
    binaries = args.macho + ([PREFS] if PREFS.is_file() and PREFS not in args.macho else [])
    print(json.dumps(resolve(None if args.no_dsc else args.dsc, binaries, args.samples), indent=2))
