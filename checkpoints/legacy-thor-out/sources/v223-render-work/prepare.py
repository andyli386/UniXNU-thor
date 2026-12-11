from pathlib import Path
import hashlib, difflib, json
p=Path(__file__).resolve().parent
base=p.parent/'v221-cadence-work'
prefix=Path('translator/crates/metal2vulkan-runtime/src')
files={'texture.rs':[('new_texture','Ok(texture)')], 'buffer.rs':[('new_buffer','Ok(self.visible(buffer))')],'buffer_descriptor.rs':[('new_buffer_with_descriptor','Ok(self.visible(buffer))'),('new_buffer_with_bytes','Ok(self.visible(buffer))')]}
patch=[];changed={}
for name,methods in files.items():
    path=prefix/name
    before=(base/path).read_text();after=before
    for method,success in methods:
        start=after.index('    pub fn '+method+'(');end=after.index('\n    }\n',start)
        body=after[start:end]
        assert body.count('        self.keep_room();\n')==1 and body.count('        '+success)==1
        body=body.replace('        self.keep_room();\n','').replace('        '+success, '        self.keep_room();\n        '+success)
        after=after[:start]+body+after[end:]
    (p/path).write_text(after)
    patch+=difflib.unified_diff(before.splitlines(True),after.splitlines(True),fromfile='a/'+str(path),tofile='b/'+str(path))
    changed[str(path)]={'before':hashlib.sha256(before.encode()).hexdigest(),'after':hashlib.sha256(after.encode()).hexdigest()}
(p/'0001-replenish-after-resource-creation.patch').write_text(''.join(patch))
(p/'selection.json').write_text(json.dumps(changed,indent=2)+'\n')
