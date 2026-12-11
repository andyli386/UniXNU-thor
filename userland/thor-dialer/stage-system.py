"""Stage the port's signed arm64 dialer in a separately mounted macOS disk-image copy."""
import argparse
import hashlib
import os
from pathlib import Path
import plistlib
import shutil
import stat
import subprocess
import tempfile
import uuid
import zipfile


def stage(ipa, root):
    root = root.resolve(strict=True)
    if not root.is_mount() or root == Path('/'):
        raise ValueError('expected a mounted guest image')
    volume = plistlib.loads(subprocess.check_output(['diskutil', 'info', '-plist', str(root)]))
    if volume.get('BusProtocol') != 'Disk Image' or volume.get('WritableVolume') is not True:
        raise ValueError('expected a writable host disk image')
    version_seed = root / 'System/Library/CoreServices/SystemVersion.plist'
    if plistlib.loads(version_seed.read_bytes()).get('ProductBuildVersion') != '22H374':
        raise ValueError('expected guest OS build 22H374')
    apps = root / 'Applications'
    destination = apps / 'ThorDialer.app'
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if apps.stat().st_uid != 0:
        raise ValueError('mount the guest image with ownership enabled')
    prefix = 'Payload/ThorDialer.app/'
    expected = {'Info.plist': 0o644, 'ThorDialer': 0o755, '_CodeSignature/CodeResources': 0o644}
    with zipfile.ZipFile(ipa) as archive, tempfile.TemporaryDirectory() as td:
        files = [f for f in archive.infolist() if not f.is_dir()]
        if sorted(f.filename for f in files) != sorted(prefix + n for n in expected):
            raise ValueError('unexpected IPA contents')
        src = Path(td) / 'ThorDialer.app'
        (src / '_CodeSignature').mkdir(parents=True)
        for f in files:
            name = f.filename[len(prefix):]
            if stat.S_ISLNK(f.external_attr >> 16) or f.file_size > 2 * 1024 * 1024:
                raise ValueError(f.filename)
            path = src / name
            path.write_bytes(archive.read(f))
            path.chmod(expected[name])
        info = plistlib.loads((src / 'Info.plist').read_bytes())
        if (info.get('CFBundleIdentifier'), info.get('CFBundleExecutable'), info.get('CFBundleDisplayName')) != (
                'org.unixnu.thor.dialer', 'ThorDialer', '拨号'):
            raise ValueError('unexpected bundle identity')
        if subprocess.check_output(['xcrun', 'lipo', '-archs', str(src / 'ThorDialer')], text=True).strip() != 'arm64':
            raise ValueError('expected a thin arm64 dialer')
        verify = ['codesign', '--verify', '--strict']
        subprocess.run(verify + [str(src)], check=True)
        staged = apps / ('.thor-dialer-' + uuid.uuid4().hex + '.app')
        try:
            shutil.copytree(src, staged)
            for name in expected:
                data = (src / name).read_bytes()
                if (staged / name).read_bytes() != data:
                    raise IOError(staged / name)
                print(name, len(data), hashlib.sha256(data).hexdigest())
            subprocess.run(verify + [str(staged)], check=True)
            os.rename(staged, destination)
        finally:
            if staged.exists():
                shutil.rmtree(staged)
    subprocess.run(['codesign', '--verify', '--strict', str(destination)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ipa', type=Path)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    stage(args.ipa, args.root)
