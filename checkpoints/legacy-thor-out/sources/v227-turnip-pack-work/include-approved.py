"""Register and stage the independently replayed timeline wait update as part of the Metal/Turnip pair."""
from pathlib import Path
import hashlib,json,subprocess,shutil,sys
w=Path(__file__).resolve().parent;o=w.parent;r=o/'v227-unified';p=r/'prepare';u=p/'turnip'
assert (w/'replay.status').read_text().strip()=='0' and (w/'turnip-test.status').read_text().strip()=='0'
def one(path,pairs):
    s=path.read_text()
    for x,y in pairs:
        assert s.count(x)==1,(path,x[:100])
        s=s.replace(x,y)
    path.write_text(s)
u.mkdir()
for name in ['verify-turnip.py','build-turnip.py','0001-bound-specific-timeline-waits.patch','turnip-build.json','test-turnip.py','test-turnip.in.cpp','turnip-test.log','turnip-test.status','replay.log','libvulkan_freedreno.dylib']:
    subprocess.run(['cp','-cp',w/name,u/name],check=True)
name='libvulkan_freedreno.dylib';blob=u/name
d=json.loads((u/'turnip-build.json').read_bytes())
sha=hashlib.sha256(blob.read_bytes()).hexdigest()
assert sha==d['candidate']['binary_sha256']=='4ba7707807e2dc0a019abf686585cb6c0a124562caf3a1f2ef790ee84cda8aab'
assert d['control']['binary_sha256']==json.loads((o/'v226-unified/unified-verification.json').read_bytes())['runtime'][name]['sha256']
uuid=subprocess.check_output(['xcrun','dwarfdump','--uuid',blob],text=True).split()[1]
scope=p/'scope.json';s=json.loads(scope.read_bytes());assert s['metal']['source_release']=='v225' and 'turnip' not in s
s['turnip']=dict(name=name,sha256=sha,bytes=blob.stat().st_size,uuid=uuid)
s['changes'].append('Bound Mesa timeline retirement during a wait for one target point, retaining full collection on allocation, counter queries and teardown.')
scope.write_text(json.dumps(s,indent=2)+'\n')
one(p/'stage-metal.py',[
('turnip_digest = hashlib.sha256((runtime / turnip).read_bytes()).hexdigest()\nassert turnip_digest == baseline["payloads"][turnip]["sha256"]','''turnip_entry = scope["turnip"]
turnip_input = root / "prepare/turnip" / turnip
turnip_spec = {key: turnip_entry[key] for key in ("bytes", "sha256", "uuid")}
turnip_digest = hashlib.sha256(turnip_input.read_bytes()).hexdigest()
assert turnip_entry["name"] == turnip
assert turnip_digest == turnip_spec["sha256"] != baseline["payloads"][turnip]["sha256"]
assert turnip_input.stat().st_size == turnip_spec["bytes"]
assert abi(turnip_input.read_bytes())["uuid"] == turnip_spec["uuid"]
assert abi(turnip_input.read_bytes())["install_name"] == abi((base/"runtime"/turnip).read_bytes())["install_name"]
subprocess.run(["/opt/homebrew/bin/python3.13", "-IB", str(root/"prepare/turnip/verify-turnip.py")], check=True, stdout=subprocess.DEVNULL)
if action == "stage":
    shutil.copy2(turnip_input, runtime / turnip)
assert (runtime/turnip).read_bytes() == turnip_input.read_bytes()'''),
('    actual["payloads"][bridge] = spec','    actual["payloads"][turnip] = turnip_spec\n    actual["payloads"][bridge] = spec'),
('actual["payloads"][turnip] == baseline["payloads"][turnip]','actual["payloads"][turnip] == turnip_spec')])
one(r/'package-v227.py',[
('v212 signed Turnip, {bridge_version} signed Metal','v227 signed Turnip, {bridge_version} signed Metal'),
('entry = metal if key == "bridge" else collector if key == "diagnostic" else None','entry = {"bridge": metal, "turnip": scope.get("turnip"), "diagnostic": collector}[key]'),
('in ("metal", "settings", "collector") if scope.get(k)','in ("metal", "turnip", "settings", "collector") if scope.get(k)')])
one(p/'record-source.py',[('{"evidence", "collector", "metal"}','{"evidence", "collector", "metal", "turnip"}')])
subprocess.run([sys.executable,'-IB',p/'stage-metal.py','stage'],check=True)
