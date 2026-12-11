from pathlib import Path
import difflib, shutil, subprocess
r=Path('../../pub-thor-branches-20261117/native-app-helper-source/userland/thor-apps')
for name in ('coordinator-observer.inc','thor-apps-install.entitlements.plist'):shutil.copy2(r/name,Path(name))
a=(r/'thor-apps-install.m').read_text(); b=a.replace('#include <dlfcn.h>','#include <dlfcn.h>\n#include <dispatch/dispatch.h>')
pos=b.index('static NSString *normalize_path(')
helper="""/* This path only reports integrity for an already registered app. Keep
 * the caller's QoS for installation, coordinator callbacks and checkpoints. */
static bool verify_present_bundle(NSString *path, const struct Application *app)
{
    __block bool verified = false;
    dispatch_semaphore_t finished = dispatch_semaphore_create(0);
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_BACKGROUND, 0),
        dispatch_block_create(DISPATCH_BLOCK_DETACHED, ^{
            @autoreleasepool {
                verified = valid_bundle(path, app);
            }
            dispatch_semaphore_signal(finished);
        }));
    dispatch_semaphore_wait(finished, DISPATCH_TIME_FOREVER);
    return verified;
}

"""
b=b[:pos]+helper+b[pos:]
needle='data_location(path,app)) && valid_bundle(path,app);'
assert b.count(needle)==1;b=b.replace(needle,'data_location(path,app)) && verify_present_bundle(path,app);')
Path('thor-apps-install.m').write_text(b);Path('0001-background-present-app-integrity-checks.patch').write_text(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/userland/thor-apps/thor-apps-install.m','b/userland/thor-apps/thor-apps-install.m')))
for tag,src in [('control',r/'thor-apps-install.m'),('candidate',Path('thor-apps-install.m'))]:
 o=Path(tag)/'thor-apps-install';o.parent.mkdir(exist_ok=True)
 subprocess.run(['xcrun','--sdk','iphoneos','clang','-target','arm64-apple-ios18.0','-fobjc-arc','-fblocks','-Os','-Wl,-no_fixup_chains','-framework','Foundation','-I.','-Wno-deprecated-declarations',str(src),'-o',str(o)],check=True)
 subprocess.run(['codesign','--force','--sign','-','--entitlements','thor-apps-install.entitlements.plist',str(o)],check=True)
 subprocess.run(['codesign','--verify','--strict',str(o)],check=True)
h=a[:a.index('@interface NSObject')]
st=a[a.index('struct Application {'):a.index('static const struct Application apps')]
digest=a[a.index('static bool application_digest'):a.index('static NSString *normalize_path')]
digest=digest.replace('    if (!path) return false;', '    observedQoS = qos_class_self(); callerThread = pthread_main_np();\n    if (!path) return false;')
fixture=h+'#include <dispatch/dispatch.h>\n#include <pthread.h>\n#include <pthread/qos.h>\n#include <assert.h>\n'+st+'static qos_class_t observedQoS;static bool callerThread;\n'+digest+helper+Path('checks.inc').read_text()
Path('tests.m').write_text(fixture)
subprocess.run(['xcrun','clang','-fobjc-arc','-fblocks','-Os','-Wno-deprecated-declarations','-framework','Foundation','tests.m','-o','tests'],check=True)
subprocess.run(['./tests'],check=True)
