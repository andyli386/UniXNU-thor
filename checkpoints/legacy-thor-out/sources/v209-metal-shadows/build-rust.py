#!/usr/bin/env python3
"""Compile only the reconstructed runtime and final bridge LTO in isolation."""
import os,subprocess,json,time
from pathlib import Path
work=Path(__file__).resolve().parent
recovery=work
toolchain=Path('/__THOR_ARCHIVE__/HOME/.rustup/toolchains/1.98.1-aarch64-apple-darwin/bin')
env=os.environ.copy()
env.update({'PATH':str(toolchain)+':'+env['PATH'], 'RUSTC':str(toolchain/'rustc'),
 'SDKROOT':subprocess.check_output(['xcrun','--sdk','iphoneos','--show-sdk-path'],text=True).strip(),
 'IPHONEOS_DEPLOYMENT_TARGET':'18.0','NMB_SCANOUT_AIR':str(work/'scanout-convert-v187-original.air'),
 'NMB_RUNTIME_ID':'624bab3918de5b978e1101517abca2b4fa426565-pong22H374-1',
 'RUSTFLAGS':'-C link-arg=-miphoneos-version-min=18.0','CARGO_INCREMENTAL':'0'})
argv=[str(toolchain/'cargo'),'build','--locked','--offline','--release','--manifest-path',str(recovery/'rust-package/Cargo.toml'),
 '--target','aarch64-apple-ios','--target-dir',str(recovery/'target'),'--features','ipados18','-vv']
(work/'recovered-rust-command.json').write_text(json.dumps({'argv':argv,'env':{k:env[k] for k in (
 'RUSTC','SDKROOT','IPHONEOS_DEPLOYMENT_TARGET','NMB_SCANOUT_AIR','NMB_RUNTIME_ID','RUSTFLAGS','CARGO_INCREMENTAL')}},indent=2)+'\n')
began=time.monotonic();result=subprocess.run(argv,env=env,cwd=recovery)
(work/'recovered-rust-exit.json').write_text(json.dumps({'exit_code':result.returncode,'elapsed_seconds':time.monotonic()-began},indent=2)+'\n')
raise SystemExit(result.returncode)
