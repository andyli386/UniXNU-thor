from pathlib import Path
import difflib,json,hashlib,subprocess,shutil
root=Path(__file__).resolve().parents[1]; out=root.parent.parent; src=out/'v205-software-display'
prefix=Path('device/drivers/PongPower');pdir=root/prefix;b=root/'build'
def run(c,**kw):
    return subprocess.run(c,check=True,capture_output=True,text=True,**kw)
down=out/'v185-modem-staging/qcom_q6v5_pas.c'
tree=json.loads((down.parent/'stock-tree.json').read_text())
row=next(i for i in tree['tree'] if i['path']=='drivers/remoteproc/qcom_q6v5_pas.c')
blob=down.read_bytes(); assert hashlib.sha1(f'blob {len(blob)}\0'.encode()+blob).hexdigest()==row['sha']
s=blob.decode()
assert '.compatible = "qcom,cape-modem-pas", .data = &cape_mpss_resource' in s
bus=s[s.index('static int do_bus_scaling'):s.index('static int adsp_start')]
assert 'int rc = 0;' in bus and 'if (IS_ERR(adsp->bus_client))' in bus and 'else\n\t\trc = icc_set_bw' in bus
start=s[s.index('static int adsp_start'):s.index('static void qcom_pas_handover')]
assert start.index('ret = do_bus_scaling')<start.index('if (ret < 0)')<start.index('scm_pas_enable_bw();\n\tret = qcom_scm_pas_auth_and_reset')
assert '.has_aggre2_clk = false' in s.split('static const struct adsp_data cape_mpss_resource')[1].split('};')[0]
fdt=out/'v203c-freeze-intake-20261123-131749.T62hzg/recovery-live.fdt'
node='/soc/remoteproc-mss@04080000'
def get(prop,typ='s',path=node):return run(['fdtget','-t',typ,str(fdt),path,prop]).stdout.strip()
assert get('compatible')=='qcom,cape-modem-pas' and get('interconnect-names')=='rproc_ddr crypto_ddr'
assert get('reg-names')=='cx mx' and get('clock-names')=='xo'
assert get('cx-uV-uA','u')==get('mx-uV-uA','u')=='384 100000'
assert get('cx-supply','u')=='30' and get('mx-supply','u')=='156'
assert get('interrupt-names')=='wdog fatal handover ready stop-ack shutdown-ack'
flags=['-std=c++17','-fsanitize=address,undefined','-I'+str(pdir),'-I'+str(src/prefix)]
run(['xcrun','clang++',*flags,str(root/'tests/probe.cpp'),'-o',str(b/'probe')]); print(run([str(b/'probe')]).stdout)
original=(out/'v183-smp2p-staging/test-mss-publish.c').read_text()
at='    refused(QcomSmemExists);wr(at+36,1);'
assert at in original
tests='''    uint32_t where=0; assert(!qcom_smem_mss_owned_stop(&smem,&where,-1) && where==at+36);
    wr(where,0xf6f6); memcpy(saved,ram,sizeof(ram));
    uint32_t bad=where+4; assert(qcom_smem_mss_owned_stop(&smem,&bad,1)==QcomSmemInvalidSignal);
    assert(qcom_smem_mss_owned_stop(&smem,&where,0)==QcomSmemInvalidSignal);
    assert(!memcmp(saved,ram,sizeof(ram)));
    assert(!qcom_smem_mss_owned_stop(&smem,&where,1) && ram[where/4]==0xf6f7);
    assert(qcom_smem_mss_owned_stop(&smem,&where,1)==QcomSmemInvalidSignal);
    assert(!qcom_smem_mss_owned_stop(&smem,&where,0) && !memcmp(saved,ram,sizeof(ram)));
'''
(b/'smem-test.c').write_text(original.replace(at,tests+at))
run(['xcrun','clang','-fsanitize=address,undefined','-I'+str(pdir),'-I'+str(src/prefix),
     str(pdir/'QcomSmem.c'),str(b/'smem-test.c'),'-o',str(b/'smem-test')])
print(run([str(b/'smem-test')]).stdout)
args=json.loads((out/'v189-cellular-admission-staging/build/arm64-compile-result.json').read_text())['command']
args=[a.replace('/v188-candidate/','/v205-software-display/') for a in args]
args[2:2]=['-I'+str(pdir),'-I'+str(src/prefix)]
args[args.index('-c')+1]=str(pdir/'PongPlatformResources.cpp')
args[args.index('-o')+1]=str(b/'PongPlatformResources.o')
for name in ['PongPlatformResources.cpp','QcomSmem.c']:
    c=args.copy()
    if name.endswith('.c'):
        c[c.index('clang++')]='clang';c[c.index('-std=gnu++17')]='-std=gnu11';c.remove('-fno-rtti')
    c[c.index('-c')+1]=str(pdir/name);c[c.index('-o')+1]=str(b/(Path(name).stem+'.o'))
    r=subprocess.run(c,capture_output=True,text=True)
    (b/(name+'.compile.log')).write_text(r.stderr)
    if r.returncode:raise RuntimeError('\n'.join(x for x in r.stderr.splitlines() if 'error:' in x))
names=['PongPlatformResources.cpp','QcomSmem.c','QcomSmem.h','ThorPas4Kernel.inc','ThorPasProbe.h','README.md']
patch=b/'0002-and-0003-combined.patch'
lines=[]
check=b/'apply';(check/prefix).mkdir(parents=True,exist_ok=True)
for n in names:
    file=prefix/n; old=root.parent/file
    if not old.exists():old=src/file
    new=root/file
    if old.exists():shutil.copyfile(old,check/file)
    elif (check/file).exists():(check/file).unlink()
    lines.extend(difflib.unified_diff(old.read_text().splitlines(True) if old.exists() else [],new.read_text().splitlines(True),
         fromfile='a/'+str(file) if old.exists() else '/dev/null',tofile='b/'+str(file)))
patch.write_text(''.join(lines))
run(['git','apply','--check',str(patch)],cwd=check)
for n in ('0002-cape-optional-provider-owned-pas-probe.patch','0003-gate-graceful-stop-on-observed-ready.patch'):
    run(['git','apply',str(root.parent/n)],cwd=check)
for n in names:
    assert (check/prefix/n).read_bytes()==(root/prefix/n).read_bytes()
print('PASS series 0002 then 0003 produces exactly the compiled sources')
print('PASS downstream blob',row['sha'],'stock compatible/clock/rails/ICC/IRQ; both ARM64 kernel objects; patch SHA',hashlib.sha256(patch.read_bytes()).hexdigest())
