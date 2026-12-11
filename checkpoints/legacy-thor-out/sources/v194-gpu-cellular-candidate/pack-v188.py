import hashlib
import os
from pathlib import Path
import json
import re
import tomllib
import runpy
import shutil
import subprocess
import tempfile

out = Path(__file__).resolve().parent
previous = out.parent / 'v187-cellular'
helpers = runpy.run_path(str(out.parent / 'v164-frame-modem' / 'pack-v164.py'))
template = previous / 'boot-thor-unixnu-v187-cellular.img'
native = out / 'kernel/kernel-ipados18-thor.macho'
candidate = out / 'boot-thor-unixnu-v188-candidate.img'
if candidate.exists() or candidate.is_symlink():
    raise SystemExit('Candidate image already exists.')
runtime_manifest = out / 'v188-patches/runtime.json'
runtime = json.loads(runtime_manifest.read_text())
if runtime.get('intermediate_only') or runtime.get('metal_fix_pending_exact_rust_archive') or runtime.get('deployable') is False:
    raise SystemExit('Cannot package an intermediate runtime.')
if not (out / 'kernel/verified.ready').is_file():
    raise SystemExit('Final kernel verification is required before packaging.')
embedded = json.loads((out / 'v188-embedded-readback.json').read_text())
if (embedded.get('intermediate_only') or embedded.get('deployable') is False
        or embedded.get('runtime_manifest_sha256') != hashlib.sha256(runtime_manifest.read_bytes()).hexdigest()
        or embedded['kernel-ipados18-thor.macho']['kernel_sha256'] != hashlib.sha256(native.read_bytes()).hexdigest()):
    raise SystemExit('Embedded readback differs from the final runtime or kernel.')
for kind in ('metal', 'turnip'):
    proof_path = out / 'runtime-build' / f'verified-{kind}-v188.json'
    proof = json.loads(proof_path.read_text())
    if (proof.get('deployable') is False or not proof.get('strict_codesign')
            or runtime.get('runtime_build_receipts_sha256', {}).get(str(proof_path.relative_to(out)))
                != hashlib.sha256(proof_path.read_bytes()).hexdigest()):
        raise SystemExit('Runtime receipt differs from the accepted payload set.')
offset, header_and_firmware, signature = helpers['android_layout'](template)
validate = helpers['validate_template']
old_title = b'[ui]\ntitle = "Thor v187 Cellular"'
validate.__globals__['REF_TITLE'] = old_title
original = f'{template}@@{offset}'
config, members, command_size = validate(original)
with native.open('rb') as stream:
    kernel_digest = hashlib.file_digest(stream, 'sha256').hexdigest()
if helpers['fat_digest'](original, helpers['KERNEL']) == kernel_digest:
    raise SystemExit('The candidate kernel matches v187.')
config = config.replace(old_title, b'[ui]\ntitle = "Thor v188 Candidate"')
replacement_args = out / 'v188-patches/boot-args.txt'
manifest = None
if replacement_args.is_file():
    original_args, = (entry['args'] for entry in tomllib.loads(config.decode())['entry'] if entry.get('type') == 'xnu')
    new_args = replacement_args.read_text().removesuffix('\n')
    if not 0 < len(new_args) <= 1023 or any(not 0x20 <= ord(char) <= 0x7e for char in new_args):
        raise SystemExit('Expected 1–1023 printable ASCII bytes of Thor boot arguments.')
    matches = list(re.finditer(rb'(?m)^[ \t]*args[ \t]*=[ \t]*("[^"\n]*")[ \t]*$', config))
    matches = [match for match in matches if tomllib.loads('v=' + match[1].decode())['v'] == original_args]
    if len(matches) != 1:
        raise SystemExit('Could not uniquely identify the template XNU argument line.')
    start, end = matches[0].span(1)
    config = config[:start] + json.dumps(new_args).encode('ascii') + config[end:]
    readback, = (entry for entry in tomllib.loads(config.decode())['entry'] if entry.get('type') == 'xnu')
    if readback['args'] != new_args:
        raise SystemExit('Rewritten XNU argument line failed TOML readback.')
    manifest_data = json.loads(helpers['fat_read'](original, helpers['MANIFEST']))
    manifest_data['boot_args'] = new_args
    manifest = (json.dumps(manifest_data, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    command_size = len(new_args)
with tempfile.TemporaryDirectory(prefix='pack-v188.', dir=out) as temporary:
    stage = Path(temporary)
    image = stage / 'boot.img'
    menu = stage / 'unixnu.toml'
    menu.write_bytes(config)
    shutil.copyfile(template, image)
    volume = f'{image}@@{offset}'
    replacements = [(native, helpers['KERNEL']), (menu, helpers['TOML'])]
    if manifest is not None:
        manifest_file = stage / 'pong-boot-manifest.json'
        manifest_file.write_bytes(manifest)
        replacements.append((manifest_file, helpers['MANIFEST']))
    for local, location in replacements:
        subprocess.run(['mcopy', '-o', '-i', volume, local, location], check=True)
    if helpers['android_layout'](image) != (offset, header_and_firmware, signature):
        raise SystemExit('The Android header, firmware, or signature changed.')
    if helpers['fat_paths'](volume) != members:
        raise SystemExit('The FAT inventory changed.')
    for member in sorted(members - {location for _, location in replacements}):
        if not member.endswith('/') and helpers['fat_digest'](volume, member) != helpers['fat_digest'](original, member):
            raise SystemExit(f'Unexpected FAT payload change: {member}')
    if (helpers['fat_read'](volume, helpers['TOML']) != config
            or helpers['fat_digest'](volume, helpers['KERNEL']) != kernel_digest):
        raise SystemExit('The candidate boot menu or kernel failed FAT readback.')
    if manifest is not None and helpers['fat_read'](volume, helpers['MANIFEST']) != manifest:
        raise SystemExit('The candidate boot manifest failed FAT readback.')
    with image.open('r+b') as stream:
        os.fsync(stream.fileno())
    os.link(image, candidate)
print(f'Readback verified for Thor v188, {command_size} boot argument bytes: {candidate}', flush=True)
