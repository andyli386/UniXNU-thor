"""Check the completed iOS static library against the archived parent and FFI surface."""
from pathlib import Path
import hashlib, json, subprocess, tempfile
p=Path(__file__).resolve().parent
baseline=p.parent/'v221-unified/prepare/metal/libpong_metal_bridge.a';fresh=p/'target/aarch64-apple-ios/release/libpong_metal_bridge.a'
def sha(f):
    with f.open('rb') as r:return hashlib.file_digest(r,'sha256').hexdigest()
def check(args):return subprocess.check_output(args,text=True,stderr=subprocess.DEVNULL).strip()
def members(a):
    buf=a.read_bytes();assert buf[:8]==b'!<arch>\n'
    pos=8;fixed={};bridge=None
    while pos<len(buf):
        head=buf[pos:pos+60];assert head[58:60]==b'`\n'
        name=head[:16].decode().rstrip();size=int(head[48:58]);data=buf[pos+60:pos+60+size]
        assert len(data)==size;pos+=60+size+(size%2)
        if name.startswith('#1/'):
            n=int(name[3:]);name=data[:n].rstrip(b'\0').decode();data=data[n:]
        if name.startswith('__.SYMDEF'):continue
        if name.startswith('pong_metal_bridge-'):
            assert bridge is None and data.startswith(bytes.fromhex('cffaedfe'));bridge=data
        else:
            assert name not in fixed;fixed[name]=hashlib.sha256(data).hexdigest()
    assert bridge is not None and fixed
    return bridge,fixed
def surface(code):
    with tempfile.NamedTemporaryFile(suffix='.o') as tmp:
        tmp.write(code);tmp.flush()
        out=check(['xcrun','nm','-gUj',tmp.name])
        build=check(['xcrun','vtool','-show-build',tmp.name])
        assert 'platform IOS' in build
        return sorted(set(s for s in out.splitlines() if s.startswith('_nmb_')))
for n in ['build','order-tests','source-check']:assert (p/(n+'.status')).read_text().strip()=='0'
exit=json.loads((p/'final-rust-exit.json').read_bytes());assert exit['exit_code']==0
bs=sha(baseline);fs=sha(fresh)
assert bs=='3c42c7eb8d761d9999a77f1e1ea1ad448e456e4e1bf61be31bd2367a44075e19' and fs!=bs
baseobj,basefixed=members(baseline);newobj,newfixed=members(fresh)
assert basefixed==newfixed and baseobj!=newobj
old,new=surface(baseobj),surface(newobj)
assert len(new)>100 and old==new
assert check(['xcrun','lipo','-archs',fresh])==check(['xcrun','lipo','-archs',baseline])=='arm64'
pr=json.loads((p/'checked-sources.json').read_bytes())
build=json.loads((p/'final-rust-command.json').read_bytes())
rec=dict(archive=str(fresh),sha256=fs,parent_sha256=bs,bytes=fresh.stat().st_size,architecture='arm64',target='aarch64-apple-ios',ffi_functions=len(new),identical_fixed_members=len(newfixed),runtime_snapshot=pr['candidate'],source_sha256=sha(p/'checked-sources.json'),flags=build['env']['RUSTFLAGS'],elapsed_s=exit['elapsed_seconds'])
(p/'archive.json').write_text(json.dumps(rec,indent=2)+'\n');print(json.dumps(rec))
