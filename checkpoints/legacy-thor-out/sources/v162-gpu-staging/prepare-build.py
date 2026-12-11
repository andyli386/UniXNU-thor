from pathlib import Path
import difflib
import hashlib
import json
import re
import shlex
import subprocess

out = Path(__file__).resolve().parent
baseline = out.parent / 'v159-turnip-staging'
build = baseline / 'build'
relative_library = 'src/freedreno/vulkan/libvulkan_freedreno.dylib'
source = baseline / 'mesa-prepared/src/freedreno/vulkan/tu_knl_darwin.cc'
updated = out / 'src' / source.name
product = out / 'runtime' / Path(relative_library).name
obj = out / 'src/tu_knl_darwin.cc.o'
original = source.read_text()
patched = original

def replace(old, new):
    global patched
    if patched.count(old) != 1:
        raise RuntimeError(f'Expected one source edit for {old[:100]!r}')
    patched = patched.replace(old, new)

replace('#include <sys/mman.h>\n', '#include <sys/mman.h>\n#include <sys/sysctl.h>\n')

# Keep all host BO lease/capability data available until the retirement copy is
# complete. Clear the sparse record under the same mutex as cache publication.
replace('''      ++retire->count;
      ++retire->enqueued;
      darwin_reap_locked(dev, retire);
   } else if (retire->failure == VK_SUCCESS) {
      /* No reusable range is reported on error. The kernel still owns the handle
       * and view; connection teardown must drain them, even if this record cannot fit. */
      retire->failure = vk_device_set_lost(&dev->vk, "deferred BO queue cannot grow; retaining native allocation");
   }
   pthread_mutex_unlock(&retire->lock);

   /* The BO structs live in a sparse array: zero the entry to mark it free. */
   memset(bo, 0, sizeof(*bo));

   u_rwlock_rdunlock(&dev->dma_bo_lock);''',
'''      ++retire->count;
      ++retire->enqueued;
   } else if (retire->failure == VK_SUCCESS) {
      /* No reusable range is reported on error. The kernel still owns the handle
       * and view; connection teardown must drain them, even if this record cannot fit. */
      retire->failure = vk_device_set_lost(&dev->vk, "deferred BO queue cannot grow; retaining native allocation");
   }

   /* Cache hits look up the same sparse record by native handle. Clear it
    * before the reap can publish that handle for reuse under this lock. */
   memset(bo, 0, sizeof(*bo));
   darwin_reap_locked(dev, retire);
   pthread_mutex_unlock(&retire->lock);

   u_rwlock_rdunlock(&dev->dma_bo_lock);''')

replace('''/* ---- submissions ---- */

struct tu_darwin_queue_submit''',
'''/* ---- submissions ---- */

static bool
darwin_backboardd(void)
{
   static const bool enabled = getprogname() && !strcmp(getprogname(), "backboardd");
   return enabled;
}

static void
darwin_backboardd_report(const char *message)
{
   (void)sysctlbyname("kern.pong_diagnostic", NULL, NULL, (void *)message, strlen(message));
}

struct tu_darwin_queue_submit''')

replace('''   if (total) {
      const NativeAdrenoAbiSubmitBuffer *all =
         util_dynarray_element(&submit->commands, NativeAdrenoAbiSubmitBuffer, 0);
      const unsigned batch''',
'''   if (total) {
      const NativeAdrenoAbiSubmitBuffer *all =
         util_dynarray_element(&submit->commands, NativeAdrenoAbiSubmitBuffer, 0);
      /* A zero handle has no mapping in the native client. Detect it across
       * the whole Vulkan submit before the first chunk reaches the GPU. */
      for (unsigned i = 0; i < total; ++i) {
         if (likely(all[i].handle))
            continue;
         if (darwin_backboardd()) {
            static unsigned reports;
            if (__atomic_fetch_add(&reports, 1, __ATOMIC_RELAXED) < 8) {
               char message[192];
               snprintf(message, sizeof(message),
                        "Pong Metal: handoff Turnip V162 invalid-IB index=%u total=%u bytes=%llu",
                        i, total, (unsigned long long)all[i].bytes);
               darwin_backboardd_report(message);
            }
         }
         return vk_device_set_lost(&dev->vk, "submit: IB %u of %u missing native BO handle", i, total);
      }
      const unsigned batch''')

replace('''   darwin_watch_memory_pressure();
   retire->pressure_seen = p_atomic_read(&darwin_memory_pressure);
   return VK_SUCCESS;
}''',
'''   darwin_watch_memory_pressure();
   retire->pressure_seen = p_atomic_read(&darwin_memory_pressure);
   if (darwin_backboardd()) {
      static pthread_once_t receipt = PTHREAD_ONCE_INIT;
      pthread_once(&receipt, [] {
         darwin_backboardd_report("Pong Metal: handoff Turnip V162 active");
      });
   }
   return VK_SUCCESS;
}''')

updated.write_text(patched)
(out / 'v162-turnip-bo-retirement.patch').write_text(''.join(difflib.unified_diff(
    original.splitlines(keepends=True), patched.splitlines(keepends=True),
    'a/src/freedreno/vulkan/tu_knl_darwin.cc', 'b/src/freedreno/vulkan/tu_knl_darwin.cc')))

commands = subprocess.check_output(['/opt/homebrew/bin/ninja', '-t', 'commands', relative_library],
                                   cwd=build, text=True).splitlines()
compile_matches = [shlex.split(x) for x in commands if re.search(r'tu_knl_darwin\.cc(?:\s|$)', x) and ' -c ' in x]
[compile_cmd] = compile_matches
link_cmd = shlex.split(commands[-1])
old_obj = compile_cmd[compile_cmd.index('-o') + 1]
old_source, = (arg for arg in compile_cmd if arg.endswith('/tu_knl_darwin.cc'))
assert (build / old_source).resolve() == source.resolve()
compile_cmd = [str(obj) if arg == old_obj else str(updated) if arg == old_source else arg for arg in compile_cmd]
compile_cmd[compile_cmd.index('-MF') + 1] = str(obj) + '.d'
compile_cmd[compile_cmd.index('-MQ') + 1] = str(obj)
assert link_cmd[link_cmd.index('-o') + 1] == relative_library and link_cmd.count(old_obj) == 1
link_cmd = [str(product) if arg == relative_library else str(obj) if arg == old_obj else arg for arg in link_cmd]
(out / 'build-commands.json').write_text(json.dumps({'cwd': str(build), 'compile': compile_cmd, 'link': link_cmd}, indent=2) + '\n')
for command in (compile_cmd, link_cmd,
                ['/usr/bin/codesign', '--force', '--sign', '-', '--pagesize', '4096', product],
                ['/usr/bin/codesign', '--verify', '--strict', product]):
    subprocess.run(command, cwd=build, check=True)

def inspect(path, tool, *arguments):
    return subprocess.check_output(['/usr/bin/xcrun', tool, *arguments, path], text=True).splitlines()

old_product = baseline / 'runtime' / product.name
assert inspect(product, 'lipo', '-archs') == ['arm64']
assert inspect(product, 'otool', '-D')[1:] == inspect(old_product, 'otool', '-D')[1:]
assert inspect(product, 'otool', '-L')[1:] == inspect(old_product, 'otool', '-L')[1:]
assert sorted(inspect(product, 'nm', '-gjU')) == sorted(inspect(old_product, 'nm', '-gjU'))
assert 'Pong Metal: handoff Turnip V162 active' in inspect(product, 'strings')
report = {'library': str(product), 'bytes': product.stat().st_size,
          'uuid': inspect(product, 'dwarfdump', '--uuid')[0].split()[1],
          'sha256': hashlib.sha256(product.read_bytes()).hexdigest(),
          'baseline': str(old_product), 'same_exports_dependency_names_abi1': True,
          'source_patch': str(out / 'v162-turnip-bo-retirement.patch')}
(out / 'verified-product.json').write_text(json.dumps(report, indent=2) + '\n')
print(json.dumps(report, indent=2))
