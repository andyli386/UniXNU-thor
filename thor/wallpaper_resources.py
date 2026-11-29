#!/usr/bin/env python3.13
"""Wallpaper of a phone persona on an iPad restore: the catalog of the iPhone restore, with its pictures.

A device that reports an iPhone on an iPad restore has no wallpaper: WallpaperKit derives the logical screen class
(402w-874h@3x~iphone here), looks for Collections~iphone.plist, then for Collections.plist, and finds neither; the
iPad's packages are named ~ipad and are rejected for a phone ("does not match the current device logical screen
class"), and PosterBoard dies with "WKWallpaperRepresentingCollectionsManager: `Collections.plist` … does not
contain valid value for keypath: 'order'".  Upstream solves it in the system volume it assembles
(userland/build-ipados18.py, phone_wallpaper_resources): phone catalog names written beside the iPad ones and
variants renamed to the phone's class.  Here the packages come from the system image of the iPhone XR restore of
the same build, which has the iPhone ones the iPad restore lacks (Bokeh and Stripe with their wallpapers, iOS 17,
Clownfish):

    python3.13 -I thor/wallpaper_resources.py copy --donor <OS image of the iPhone restore> --manifest <its BuildManifest.plist>
         --target-root <mounted working copy of the system window> --class 402w-874h@3x~iphone --report <json> [--dry-run]

  -  every file of the donor's /Library/Wallpaper/Collections is written into the same place of the guest; a file
     the guest already has with the same bytes stays;
  -  a variant package named for the donor's screen class (…-414w-896h@2x~iphone.wallpaper) is written under the
     phone's class instead and its Wallpaper.plist says that class (as upstream does with the iPad pictures);
  -  Collections~iphone.plist and Collections.plist: the donor's order, cut to the collections that are installed;
     DefaultWallpapers~iphone.plist and DefaultWallpapers.plist: the donor's, and the default must be installed with
     a variant of the phone's class; Wallpapers~iphone.plist and Wallpapers.plist: the guest's iPad list, cut to
     the entries whose path exists (as upstream).
The iPad packages stay.  Apple's files stay on this Mac; the report holds paths, sizes and digests only.
"""
import argparse
import json
import os
import plistlib
import re
import stat
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from phone_resources import place_file, sha       # noqa: E402
assert __debug__, "verification needs assertions"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools/apfs'))
import apfs                                                     # noqa: E402

WALLPAPER = 'Library/Wallpaper'
COLLECTIONS = WALLPAPER + '/Collections'
PACKAGE = '.wallpaperCollection'
VARIANT = '.wallpaper'
CLASS = re.compile(r'^(?P<stem>.+)-(?P<class>\d+w-\d+h@\dx~[a-z]+)\.wallpaper$')     # 7565.iOS_17-414w-896h@2x~iphone.wallpaper


def files_under(volume, oid, relative, out):
    for name, child, _kind in sorted(volume.dir_entries(oid)):
        node = volume.inode(child)
        if node is None:
            continue
        rel = relative / name
        if node.is_dir:
            files_under(volume, child, rel, out)
        elif node.is_reg:
            out.append((rel, node))


def same_format(data, value):
    """a value written back in the format the file had"""
    return plistlib.dumps(value, fmt=plistlib.FMT_BINARY if data[:8] == b'bplist00' else plistlib.FMT_XML, sort_keys=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=['copy'])
    parser.add_argument('--donor', required=True, type=Path, help='the system image (the OS member) of the iPhone restore')
    parser.add_argument('--manifest', required=True, type=Path, help='BuildManifest.plist of the iPhone restore')
    parser.add_argument('--target-root', required=True, type=Path, help='the mounted working copy of the system window')
    parser.add_argument('--class', required=True, dest='screen_class', help='the logical screen class of the phone persona, for example 402w-874h@3x~iphone')
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    if '~' not in args.screen_class or 'w-' not in args.screen_class or '@' not in args.screen_class or '/' in args.screen_class:
        raise SystemExit('--class is a logical screen class such as 402w-874h@3x~iphone')
    root = args.target_root

    release = plistlib.loads(args.manifest.read_bytes())
    if (release['ProductVersion'], release['ProductBuildVersion']) != ('18.7.10', '22H374'):
        raise SystemExit('the donor restore must be the 18.7.10 / 22H374 build the guest runs')
    if not any(product.startswith('iPhone') for product in release['SupportedProductTypes']):
        raise SystemExit('an iPhone restore is the donor')
    guest = plistlib.loads((root / 'System/Library/CoreServices/SystemVersion.plist').read_bytes())
    if (guest.get('ProductVersion'), guest.get('ProductBuildVersion')) != ('18.7.10', '22H374'):
        raise SystemExit(f'the guest is {guest.get("ProductVersion")} {guest.get("ProductBuildVersion")}, not 18.7.10 / 22H374')
    if not (root / COLLECTIONS).is_dir() or not (root / COLLECTIONS / 'Collections~ipad.plist').is_file():
        raise SystemExit(f'{root / COLLECTIONS}: not the system window of the iPad restore')

    container = apfs.Container(str(args.donor))
    plan, same, classes, renamed = [], 0, set(), []
    try:
        volume = apfs.pick_volume(container, None)
        donor = plistlib.loads(volume.inode(volume.lookup('/System/Library/CoreServices/SystemVersion.plist')[0]).contents())
        if (donor.get('ProductVersion'), donor.get('ProductBuildVersion')) != ('18.7.10', '22H374'):
            raise SystemExit(f'the donor image is {donor.get("ProductVersion")} {donor.get("ProductBuildVersion")}')
        hit = volume.lookup('/' + COLLECTIONS)
        if not hit or not volume.inode(hit[0]).is_dir:
            raise SystemExit('the donor has no /Library/Wallpaper/Collections')
        files = []
        files_under(volume, hit[0], Path(), files)
        for rel, node in files:
            if rel == Path('Collections~iphone.plist'):
                continue                                    # the order is cut to what is installed, see below
            data = node.contents()
            target, moved = rel, False
            parts = rel.parts
            named = CLASS.search(parts[2]) if len(parts) >= 3 and parts[1] == 'Wallpapers' and parts[2].endswith(VARIANT) else None
            if named:
                stem, donor_class = named.group('stem'), named.group('class')
                classes.add(donor_class)
                if donor_class != args.screen_class:
                    target = Path(*parts[:2]) / (stem + '-' + args.screen_class + VARIANT) / Path(*parts[3:])
                    moved = True
                    if parts[3:] == ('Wallpaper.plist',):
                        value = plistlib.loads(data)
                        if value.get('logicalScreenClass') != donor_class:
                            raise SystemExit(f'{rel}: the manifest names {value.get("logicalScreenClass")!r}, the package {donor_class!r}')
                        value['logicalScreenClass'] = args.screen_class
                        data = same_format(data, value)
                        renamed.append((Path(COLLECTIONS) / target).as_posix())
            dest = root / COLLECTIONS / target
            if dest.is_symlink() or (dest.exists() and not dest.is_file()):
                raise SystemExit(f'not a plain file where a file is due: {dest}')
            if dest.is_file() and dest.stat().st_size == len(data) and sha(dest.read_bytes()) == sha(data):
                same += 1
                continue
            plan.append(dict(path=(Path(COLLECTIONS) / target).as_posix(), donor=(Path(COLLECTIONS) / rel).as_posix(),
                             bytes=len(data), mode=stat.S_IMODE(node.mode), data=data, exists=dest.exists(), moved=moved))

        def donor_file(name):
            place = volume.lookup('/' + WALLPAPER + '/' + name)
            return volume.inode(place[0]).contents() if place else None

        default, order = donor_file('DefaultWallpapers~iphone.plist'), donor_file('Collections/Collections~iphone.plist')
    finally:
        container.close()
    if not default or not order:
        raise SystemExit('the donor has no DefaultWallpapers~iphone.plist or Collections~iphone.plist')

    # which collections will be installed: those of the guest and those this run writes
    installed = {}
    for package in sorted((root / COLLECTIONS).glob('*' + PACKAGE)):
        manifest = package / 'WallpaperCollection.plist'
        if package.is_dir() and not package.is_symlink() and manifest.is_file():
            identifier = plistlib.loads(manifest.read_bytes()).get('identifier')
            if identifier:
                installed[package.name] = identifier
    for item in plan:
        parts = Path(item['path']).relative_to(Path(COLLECTIONS)).parts
        if len(parts) == 2 and parts[1] == 'WallpaperCollection.plist':
            identifier = plistlib.loads(item['data']).get('identifier')
            if identifier:
                installed[parts[0]] = identifier

    order_value = plistlib.loads(order)
    if not isinstance(order_value, dict) or not isinstance(order_value.get('order'), list):
        raise SystemExit('the donor\'s Collections~iphone.plist is not a dictionary with an order')
    order_value['order'] = [key for key in order_value['order'] if key in installed.values()]
    plists = [(WALLPAPER + '/' + name, data) for name, data in (
        ('Collections/Collections~iphone.plist', same_format(order, order_value)), ('Collections/Collections.plist', same_format(order, order_value)),
        ('DefaultWallpapers~iphone.plist', default), ('DefaultWallpapers.plist', default))]
    ipad_list = root / WALLPAPER / 'Wallpapers~ipad.plist'
    if ipad_list.is_file():
        raw = ipad_list.read_bytes()
        value = plistlib.loads(raw)
        if isinstance(value, list):
            value = [item for item in value if not isinstance(item, dict) or not item.get('path') or (root / WALLPAPER / item['path']).exists()]
            plists += [(WALLPAPER + '/' + name, same_format(raw, value)) for name in ('Wallpapers~iphone.plist', 'Wallpapers.plist')]
    for name, data in plists:
        dest = root / name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            raise SystemExit(f'not a plain file where a file is due: {dest}')
        if dest.is_file() and dest.read_bytes() == data:
            continue
        plan.append(dict(path=name, donor=None, bytes=len(data), mode=0o644, data=data, exists=dest.exists(), moved=False))

    # the default wallpaper must be installed with a variant of the phone's class
    default_value = plistlib.loads(default)
    selection = default_value.get('default') if isinstance(default_value, dict) else None
    if not isinstance(selection, dict) or 'collectionIdentifier' not in selection or 'wallpaperIdentifier' not in selection:
        raise SystemExit('the donor names no default wallpaper')
    default_ok = False
    planned = {item['path']: item['data'] for item in plan}
    for name, identifier in installed.items():
        if identifier != selection['collectionIdentifier']:
            continue
        wall_dir = root / COLLECTIONS / name / 'Wallpapers'
        prefix = COLLECTIONS + '/' + name + '/Wallpapers/'
        depth = len(Path(prefix[:-1]).parts)                 # the variant directory's own name is the part after it
        names = {Path(path).parts[depth] for path in planned if path.startswith(prefix)}
        if wall_dir.is_dir():
            names |= {variant.name for variant in wall_dir.glob('*' + VARIANT)}
        for variant in names:
            entry = (Path(COLLECTIONS) / name / 'Wallpapers' / variant / 'Wallpaper.plist').as_posix()
            path = root / entry
            if entry not in planned and not path.is_file():
                continue
            data = planned.get(entry) or path.read_bytes()
            value = plistlib.loads(data)
            if str(value.get('identifier')) == str(selection['wallpaperIdentifier']) and value.get('logicalScreenClass') == args.screen_class:
                default_ok = True
    if not default_ok:
        raise SystemExit(f'the default wallpaper {selection} is not installed with a variant of {args.screen_class}')

    directories = sorted({(root / item['path']).parent for item in plan if not (root / item['path']).parent.is_dir()}, key=lambda p: len(p.parts))
    new = sum(1 for item in plan if not item['exists'])
    total = sum(item['bytes'] for item in plan)
    print(f'{len(plan)} files to write ({total} bytes): {new} new, {len(plan) - new} replacing a file; {same} already the same; '
          f'{len(directories)} new directories; donor classes {sorted(classes)}, variants renamed: {len(renamed)}', file=sys.stderr)
    if args.dry_run:
        for item in plan:
            note = f'   <- {item["donor"]}' if item['donor'] and item['donor'] != item['path'] else ''
            print(f'  {"replace" if item["exists"] else "new    "} {item["bytes"]:>10}  {item["path"]}{note}')
        return
    made = []
    for directory in directories:                           # with the directories above them
        missing = [p for p in [directory] + list(directory.parents) if not p.is_dir() and p != root and root in p.parents]
        directory.mkdir(parents=True, exist_ok=True)
        made += missing
    for directory in made:
        directory.chmod(0o755)
    for item in plan:
        place_file(root, item['path'], item['data'], item['mode'])
    report = dict(donor=args.donor.name, build='22H374', screen_class=args.screen_class, donor_classes=sorted(classes),
                  renamed_variants=sorted(renamed), installed=installed, order=order_value['order'], default=selection,
                  files=[dict(path=item['path'], donor=item['donor'], bytes=item['bytes'], mode=oct(item['mode']),
                              sha256=sha(item['data']), replaced=item['exists']) for item in plan],
                  same=same, total_bytes=total)
    if args.report:
        args.report.write_text(json.dumps(report, indent=1) + '\n')
    print(f'written {len(plan)} files ({total} bytes) and {len(made)} directories; report {args.report}')


if __name__ == '__main__':
    main()
