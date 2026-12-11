import pathlib,subprocess,hashlib
w=pathlib.Path(__file__).resolve().parent
base=w.parent/'v209-metal-shadows'
rustc='/__THOR_ARCHIVE__/HOME/.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin/rustc'
for mode, root in [('baseline',base),('candidate',w)]:
 s=(root/'translator/crates/metal2vulkan-runtime/src/memory.rs').read_text()
 fn=s[s.index('fn place(\n    memory:'):].split('\n}',1)[0]+'\n}\n'
 fn+=s[s.index('pub(super) fn keep_room('):].split('\n}',1)[0]+'\n}\n'
 src=(w/'harness.rs').read_text().replace('@PRODUCTION@',fn)
 f=w/(mode+'.rs');f.write_text(src)
 subprocess.run([rustc,'--edition=2024','-O',str(f),'-o',str(w/mode)],check=True)
 r=subprocess.run([str(w/mode),mode],text=True,capture_output=True,timeout=15)
 (w/(mode+'-test.log')).write_text(r.stdout+r.stderr);print(mode,r.stdout+r.stderr,flush=True);r.check_returncode()
