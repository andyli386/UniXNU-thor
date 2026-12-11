"""Rebuild every archive member of PongPower and Adreno from the locked parent and selected patches."""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
w=Path(__file__).resolve().parent
o=next(p for p in w.parents if (p/'v225-unified/package-v225.py').is_file())
base=o/'v225-unified'
candidate=o/'v226-unified'
prep=candidate/'prepare'
arg=argparse.ArgumentParser()
arg.add_argument('mode',choices=['parent','candidate'])
mode=arg.parse_args().mode
def digest(file):
    with file.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
def run(args,cwd=None,env=None):
    result=subprocess.run(args,cwd=cwd,env=env,capture_output=True,text=True)
    if result.returncode: raise RuntimeError(f'{args}\n{result.stdout[-500:]}\n{result.stderr[-1500:]}')
    return result.stdout
def members(archive):
    return [n for n in run(['xcrun','ar','-t',archive]).splitlines() if not n.startswith('__.SYMDEF')]
with tempfile.TemporaryDirectory() as td:
    temp=Path(td).resolve()
    device=temp/'device'
    device.mkdir()
    for part in ('scripts','drivers','mac-build','configs'):
        source=base/'device'/part
        run(['cp','-cRp',source.resolve(),device/part])
    tree=temp/'build-tree'
    tree.mkdir()
    (tree/'.cache').symlink_to(base/'build-tree/.cache',target_is_directory=True)
    scope=json.loads((prep/'scope.json').read_bytes())
    touched=set()
    if mode=='candidate':
        for item in scope['patches']:
            patch=prep/item['file'];assert digest(patch)==item['sha256']
            directory=Path(item['directory'])
            rels=[directory/row[6:].split('\t')[0] for row in patch.read_text().splitlines() if row.startswith('+++ b/')]
            if not any(n.parts[0]=='device' for n in rels):continue
            assert all('..' not in n.parts and not n.is_absolute() for n in rels)
            for name in rels:
                clone=temp/name;original=base/name
                clone.parent.mkdir(parents=True,exist_ok=True)
                if clone.is_symlink():
                    assert name not in touched
                    clone.unlink()
                if not clone.exists() and original.is_file():shutil.copyfile(original,clone)
                assert clone.parent.resolve().is_relative_to(temp),name
            run(['patch','--batch','--fuzz=0','-s','-p1','-i',patch],cwd=temp/directory)
            touched.update(rels)
        for n in touched:assert digest(temp/n)==digest(candidate/n),n
    env=dict(os.environ,PONG_SHENG_ROOT=str(base/'build-tree'),CCC_OVERRIDE_OPTIONS='+-fmacro-prefix-map='+str(device.resolve())+'='+str((base if mode=='parent' else candidate)/'device'))
    run([sys.executable,'-IB',device/'scripts/build-pong-power-native.py','--tree',tree],env=env)
    run([sys.executable,'-IB',device/'scripts/build-pong-adreno-platform.py','--tree',tree,'--guest-build','22H374','--output-dir',tree/'build/pong-adreno','--firmware-dir',o.parent/'pong-work/private-inputs/thor-adreno730'],env=env)
    result={'objects':{},'archive_members':{},'patched_files':sorted(str(n) for n in touched)}
    for group,archive in [('pong-power','libPongPower.a'),('pong-adreno','libPongAdrenoPlatform.a')]:
        objdir=tree/'build'/group
        ref=(base if mode=='parent' else candidate)/'build-tree/build'/group
        actual=members(objdir/archive)
        assert actual==members(ref/archive),(group,actual,members(ref/archive))
        for n in actual:
            left=subprocess.check_output(['xcrun','ar','p',str(ref/archive),n])
            right=subprocess.check_output(['xcrun','ar','p',str(objdir/archive),n])
            if left!=right:
                (w/('independent-mismatch-'+n)).write_bytes(right)
                raise AssertionError((n,len(left),len(right)))
        result['archive_members'][group]=actual
        for file in sorted(objdir.glob('*.o')):
            sha=digest(file)
            assert sha==digest(ref/file.name),(file,sha,digest(ref/file.name))
            result['objects'][str(Path(group)/file.name)]=sha
    print(json.dumps(result,indent=2))
