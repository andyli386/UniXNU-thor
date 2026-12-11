from pathlib import Path
import hashlib,subprocess
here=Path(__file__).resolve().parent
s=(here/'MiniIOMobileFramebuffer.cpp').read_text()
scope=s[s.index('IOMobileFramebuffer::show('):]
before=scope.index('photosTop.observe(base->pixels(), base->info.bytesPerRow, nullptr, 0);')
after=scope.index('photosTop.observe(base->pixels(), base->info.bytesPerRow, fBase, fRowBytes);')
assert scope.index('if (!MiniIOSurfaceDrawn(')<scope.index('return kIOReturnNotReady;')<scope.index('readers.held[layer] = surfaces[layer];')<before
assert scope.index('if(pong_scanout_quarantined()')<before<scope.index('drawLayer(s, src, dst);')<after<scope.index('readers.release();')
assert 'fThorSoftware120Cadence' not in scope[scope.index('const unsigned photosFrame'):scope.index('unsigned photosMask')]
assert 'base->' not in scope[scope.index('if (photosReport && photosRole'):scope.index('if (cadenceReceipt) {')]
for v in ['v205-software-display','v206-optimized']:
    root=here.parent/v/'build-tree/.cache/xnu-work'
    subprocess.run(['git','apply','--check',str(here/'0001-sample-photos-top-band.patch')],cwd=root,check=True)
src=here.parent/'v206-optimized/build-tree/.cache/xnu-work/iokit/Kernel/MiniIOSurface.cpp'
s=src.read_text()
body=s[s.index('MiniIOSurfaceDrawn(MiniIOSurface *surface'):s.index('void MiniIOSurfaceDisplayDone(MiniIOSurface *surface)')]
assert 'while (surface->gpuWriters && !surface->gpuFailed' in body
assert 'const bool ready = !surface->gpuWriters && !surface->gpuFailed && !surface->drawn;' in body
assert body.index('if (ready)')<body.index('surface->displayReaders++;')
line=(here/'MiniIOMobileFramebuffer.cpp').read_text()
assert 'fThorNativeCpuCopy = nativeThorWorkspace && !fGpuOnly && gThorNativeGpuCopy == 0;' in line
assert 'fThorObserveFrames = fThorRetainedCadence || (nativeThorWorkspace && frameLog);' in line
print('PASS: v205/v206 apply, actual writer gate / reader scope / native CPU hardware-mode predicate / no late surface access')
