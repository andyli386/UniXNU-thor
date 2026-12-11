from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
base=p.parent.parent/'v226-unified/prepare/recovery-reader/read-stall-events.py'
text=base.read_text()
function='''def role_history(records):
    """Expand kernel role transitions kept together in CRC-checked journal slots."""
    roles = {}
    gaps = {}
    for row in records:
        line = row['line']
        if row['role'] != 'runningboardd' or not line.startswith('thor-role-v227 '):
            continue
        header = re.fullmatch(r'thor-role-v227 first=([1-9][0-9]*) lost=([0-9]+) events=(.+)', line)
        if not header:
            raise ValueError('invalid role receipt')
        first, lost = map(int, header.groups()[:2])
        batch = header[3].split(',')
        if not 0 <= lost < first or not 1 <= len(batch) <= 4 or first + len(batch) > 2**64:
            raise ValueError('invalid role receipt sequence')
        owner = (row['boot'], row['pid'], row['instance'])
        if lost:
            gaps[(*owner, first)] = lost
        for index, item in enumerate(batch):
            fields = item.split('/')
            if len(fields) != 4:
                raise ValueError('invalid role event')
            at, pid, fg, name = fields
            if not (at.isascii() and at.isdigit() and 0 < int(at) < 2**64 and
                    pid.isascii() and pid.isdigit() and 0 < int(pid) < 2**31 and
                    fg in ('0', '1') and 1 <= len(name) <= 31 and
                    all(33 <= ord(ch) <= 126 and ch not in '/,' for ch in name)):
                raise ValueError('invalid role event content')
            key = (*owner, first + index)
            event = dict(boot=owner[0], writer_pid=owner[1], instance=owner[2], serial=key[-1],
                         at_us=int(at), pid=int(pid), foreground=bool(int(fg)), name=name)
            if key in roles and roles[key] != event:
                raise ValueError('conflicting copies of role event')
            roles[key] = event
    ordered = sorted(roles)
    discontinuities = []
    for a,b in zip(ordered,ordered[1:]):
        if a[:3]==b[:3] and b[-1] > a[-1]+1:
            discontinuities.append(dict(writer_pid=b[1],instance=b[2],after=a[-1],before=b[-1]))
    return dict(events=[roles[k] for k in ordered],
                writer_overflows=[dict(writer_pid=k[1],instance=k[2],before=k[3],lost=gaps[k]) for k in sorted(gaps)],
                sequence_gaps=discontinuities)


'''
s=text.replace('import json\n','import json\nimport re\n').replace('def main():',function+'def main():')
s=s.replace('    args = parser.parse_args()', '''    parser.add_argument("--role-history", action="store_true", help="include application foreground/background events")
    args = parser.parse_args()
    if args.role_history and not args.boot:
        parser.error("--role-history requires --boot")''')
s=s.replace('    print(json.dumps({"files": files, "events": records}, ensure_ascii=False, indent=2))','''    result = {"files": files, "events": records}
    if args.role_history:
        result["role_history"] = role_history(records)
    print(json.dumps(result, ensure_ascii=False, indent=2))''')
(p/'read-stall-events.py').write_text(s)
rel='prepare/recovery-reader/read-stall-events.py'
(p/'read-role-history.patch').write_text(''.join(difflib.unified_diff(text.splitlines(True),s.splitlines(True),'a/'+rel,'b/'+rel)))
