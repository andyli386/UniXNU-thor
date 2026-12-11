from pathlib import Path
w=Path(__file__).resolve().parent;p=w.parent/'v226-unified/prepare'
a=p/'audit-driver-objects.py';s=a.read_text()
s=s.replace('groups=[]','''scope=json.loads((Path(__file__).resolve().parent/'scope.json').read_bytes())
expected_changes=set(scope['changed_objects'])
groups=[]''',1)
s=s.replace("""    objects=[q.relative_to(before) for q in p.glob('*.o')]
    assert {q.name for q in p.glob('*.o')}=={q.name for q in (after/d).glob('*.o')}
    groups.extend(objects)""","""    old_names={q.name for q in p.glob('*.o')}
    new_names={q.name for q in (after/d).glob('*.o')}
    assert old_names <= new_names and all(str(Path(d)/n) in expected_changes for n in new_names-old_names),(d,new_names-old_names)
    groups.extend(Path(d)/n for n in sorted(new_names))""")
s=s.replace('    a=sections(before/n);b=sections(after/n)\n    assert a and b,n','    a=sections(before/n) if (before/n).is_file() else {}\n    b=sections(after/n)\n    assert b,n')
anchor='records={}'
assert s.count(anchor)==1
s=s.replace(anchor,"""# The kernel list also includes unchanged modules whose build rules rerun at the new root.
# Inspect every listed object with different attributes, including assembly units.
for entry in (after/special/'link.filelist').read_text().splitlines():
    candidate=Path(entry)
    n=candidate.relative_to(after)
    other=before/n
    assert other.is_file(),n
    if candidate.stat().st_size!=other.stat().st_size or candidate.stat().st_mtime_ns!=other.stat().st_mtime_ns:
        if n not in groups:
            groups.append(n)
"""+anchor)
a.write_text(s)
f=p/'record-source.py';s=f.read_text();a=s.index('    blob = subprocess.check_output');b=s.index('actual = ',a)
s=s[:a]+'''    compiled=directory/sub.name
    staged_name=scope.get("link_aliases",{}).get(name,sub.name)
    members=subprocess.check_output(["xcrun","ar","-t",str(libs[0])],text=True).splitlines()
    assert members.count(staged_name)==1,(name,staged_name)
    linked_obj=directory/staged_name
    blob = subprocess.check_output(["xcrun", "ar", "p", str(libs[0]), staged_name])
    assert blob and blob==linked_obj.read_bytes(),name
    if staged_name!=sub.name:
        assert staged_name==sub.name.removesuffix(".o")+".late.o" and sub.name not in members and str(sub.parent/staged_name) in changed,name
    archives[name] = {"archive": str(libs[0].relative_to(root)),
                      "member": staged_name, "member_sha256":digest(linked_obj), "object_sha256": digest(compiled)}
for name, expected in scope.get("independent_driver_objects", {}).items():
    assert archives[name]["object_sha256"] == expected, (name,archives[name],expected)
'''+s[b:]
key='assert any("(__TEXT_EXEC,__text) external _pong_touch_last_event_time" in line for line in linked.splitlines())'
assert s.count(key)==1
s=s.replace(key,key+'''
for symbol in scope.get('linked_symbols',[]):
    assert any(line.rstrip().endswith(' '+symbol) and 'undefined' not in line for line in linked.splitlines()),symbol''')
f.write_text(s)
