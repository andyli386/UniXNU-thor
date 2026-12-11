from pathlib import Path

s = Path('patched.cpp').read_text()
heads = [
    'static MiniIOSurface *\nsurfaceDropHolder(',
    'static void\nsurfaceUnhold(',
    'void\nMiniIOSurfaceDrop(',
    'IOReturn\nIOSurfaceRootUserClient::clientClose(',
    'static void\nremoveRefUsage(',
    'static void\ndetachRefHolder(',
    'static void\nreleaseDetachedRef(',
    'void\nIOSurfaceRootUserClient::closeSurfaces(',
    'void\nIOSurfaceRootUserClient::free(',
    'struct minisurf_client_ref *\nIOSurfaceRootUserClient::findRef(',
    'struct minisurf_client_ref\nIOSurfaceRootUserClient::takeRef(',
    'void\nIOSurfaceRootUserClient::dropRef(',
    'unsigned\nIOSurfaceRootUserClient::poisonGpuHolds(',
    'IOReturn\nIOSurfaceRootUserClient::trapRelease(',
]
bodies = []
for head in heads:
    begin = s.index(head)
    depth = 0
    for end in range(s.index('{', begin), len(s)):
        if s[end] == '{':
            depth += 1
        elif s[end] == '}':
            depth -= 1
            if depth == 0:
                break
    bodies.append(s[begin:end+1])
Path('exact-bodies.inc').write_text('\n\n'.join(bodies) + '\n')
