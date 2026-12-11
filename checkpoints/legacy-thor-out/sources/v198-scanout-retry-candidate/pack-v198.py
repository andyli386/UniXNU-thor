from pathlib import Path
import hashlib, json, runpy, shutil, subprocess, tempfile, os, re
base=Path('/__THOR_ARCHIVE__/THOR_LEGACY')
out=base/'thor-out/v198-scanout-retry-candidate'
source=base/'thor-out/v196-gpu120-candidate/boot-thor-unixnu-v196-gpu120.img'
kernel=out/'kernel/kernel-ipados18-thor.macho'
candidate=out/'boot-thor-unixnu-v198-scanout-retry.img'
if candidate.exists(): raise SystemExit('candidate exists')
h=runpy.run_path(str(base/'thor-out/v164-frame-modem/pack-v164.py'))
offset,prefix,signature=h['android_layout'](source)
orig=f'{source}@@{offset}'
paths=h['fat_paths'](orig)
config=h['fat_read'](orig,h['TOML'])
manifest_raw=h['fat_read'](orig,h['MANIFEST'])
manifest=json.loads(manifest_raw)
old_title=re.search(rb'(?m)^title = "[^"]+"$',config)
if not old_title: raise SystemExit('missing menu title')
new_config=config[:old_title.start()]+b'title = "Thor v198 GPU worker wait"'+config[old_title.end():]
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
ksha=sha(kernel)
# Evidence that the newly built prelinked kernel carries the selected UI payload and worker code.
blob=kernel.read_bytes()
ui=(out/'../v196-gpu120-candidate/runtime/libpong-ui.dylib').resolve().read_bytes()
if blob.count(ui)!=1: raise SystemExit(f'embedded UI payload count {blob.count(ui)}')
# The marker is emitted as a separate NUL-terminated log string in the
# prelinked image; it is not concatenated with the ``PONG SCANOUT`` prefix.
if b'actual framebuffer handoff available' not in blob: raise SystemExit('scanout marker missing')
manifest.update({
    'version':197,
    'candidate_parent':'v196-gpu120-candidate',
    'candidate_change':'bounded 12 ms worker wait plus retry of transient scanout initialization; v195 pre-submit no-poison runtime retained',
    'kernel_sha256':ksha,
    'runtime_source':'v196-gpu120-candidate (v195-pre-submit-abort Metal bridge)',
    'hardware_validated':False,
    'flash_performed':False,
    'fastboot_boot_performed':False,
})
new_manifest=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
with tempfile.TemporaryDirectory(prefix='pack-v198-',dir=out) as td:
    td=Path(td); image=td/'boot.img'; menu=td/'unixnu.toml'; mf=td/'manifest.json'
    shutil.copyfile(source,image); menu.write_bytes(new_config); mf.write_bytes(new_manifest)
    vol=f'{image}@@{offset}'
    for local,remote in [(kernel,h['KERNEL']),(menu,h['TOML']),(mf,h['MANIFEST'])]:
        subprocess.run(['mcopy','-o','-i',vol,str(local),remote],check=True)
    if h['android_layout'](image)!=(offset,prefix,signature): raise SystemExit('android layout changed')
    if h['fat_paths'](vol)!=paths: raise SystemExit('FAT inventory changed')
    # mcopy updates directory timestamps while replacing files.  Directory
    # pseudo-members have no stable byte stream, so compare only regular files.
    for member in sorted(paths-{h['KERNEL'],h['TOML'],h['MANIFEST']}):
        if member.endswith('/'):
            continue
        if h['fat_digest'](vol,member)!=h['fat_digest'](orig,member): raise SystemExit('unexpected FAT change '+member)
    if h['fat_digest'](vol,h['KERNEL'])!=ksha: raise SystemExit('kernel readback mismatch')
    if h['fat_read'](vol,h['TOML'])!=new_config: raise SystemExit('menu readback mismatch')
    if h['fat_read'](vol,h['MANIFEST'])!=new_manifest: raise SystemExit('manifest readback mismatch')
    with image.open('r+b') as f: os.fsync(f.fileno())
    os.link(image,candidate)
meta={
 'version':197,
 'image':str(candidate),
 'image_bytes':candidate.stat().st_size,
 'image_sha256':sha(candidate),
 'source_image':str(source),
 'source_image_sha256':sha(source),
 'kernel':str(kernel),
 'kernel_sha256':ksha,
 'kernel_native_sha256':sha(out/'kernel/mach.development.pong'),
 'runtime_source':'v196-gpu120-candidate/v195-pre-submit-abort',
 'boot_args':manifest.get('boot_args'),
 'fat_readback':True,
 'android_header_unchanged':True,
 'fat_inventory_unchanged':True,
 'hardware_validated':False,
 'flash_performed':False,
 'fastboot_boot_performed':False,
 'cellular':{'auth_allowed':False,'status':'blocked','new_icc_rpmh_transactions':0,'new_auth_calls':0,'hardware_validated':False},
 'scope':['fb_copy=1 GPU copy/scanout','pong_bo_prewarm=0','bounded 12ms worker handoff wait','v195 pre-submit no-poison runtime'],
}
(out/'BUILD.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(meta,ensure_ascii=False,indent=2))
