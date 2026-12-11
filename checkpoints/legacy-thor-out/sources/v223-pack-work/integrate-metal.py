from pathlib import Path
import subprocess,hashlib,json,shutil,fcntl
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v223-unified';p=r/'prepare';t=o/'v223-render-work';m=p/'metal';ref=o/'v221-unified/prepare'
def sha(f):
    with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
assert (w/'metal-control.status').read_text().strip()==(t/'archive.status').read_text().strip()=='0'
receipt=json.loads((t/'archive.json').read_bytes());a=Path(receipt['archive']);assert sha(a)==receipt['sha256']
m.mkdir(exist_ok=True);shutil.copy2(a,m/'libpong_metal_bridge.a');ep=t/'0001-replenish-after-resource-creation.patch';shutil.copy2(ep,m/ep.name)
sel=dict(sources=json.loads((t/'selection.json').read_bytes()),patch=ep.name,patch_sha256=sha(ep),archive_sha256=sha(a))
(m/'selection.json').write_text(json.dumps(sel,indent=2)+'\n')
shutil.copy2(w/'build-metal.py',p/'build-metal.py');shutil.copy2(w/'metal-control.json',p/'evidence/metal-control.json')
stage=p/'stage-metal.py';stage.write_text((ref/'stage-metal.py').read_text().replace('v221','v223').replace('v220','v222'))
ident=json.loads(subprocess.check_output(['/opt/homebrew/bin/python3.13','-IB',p/'build-metal.py','build']))
sf=p/'scope.json';lock=(p/'.scope.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX)
s=json.loads(sf.read_bytes());s['metal']=dict(name='PongMetalBridge.dylib',bytes=ident['bytes'],sha256=ident['bridge_sha256'],uuid=ident['uuid'])
s['changes'].append('Request speculative Metal buffer-pool replenishment after finishing the foreground allocation to avoid competing for the same pages on the triggering call.')
sf.write_text(json.dumps(s,indent=2)+'\n');fcntl.flock(lock,fcntl.LOCK_UN)
subprocess.run(['/opt/homebrew/bin/python3.13','-IB',stage,'stage'],check=True)
