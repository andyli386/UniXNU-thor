from pathlib import Path
import difflib,subprocess,json
w=Path(__file__).resolve().parent;b=w.parent/'v226-unified/build-tree';rel='iokit/Kernel/MiniIOMobileFramebuffer.cpp'
p=w/'MiniIOMobileFramebuffer.cpp';old=p.read_text();guard='if ((phase.revision & 0xffff0000u) != 0x80010000u) return;'
assert old.count(guard)==1
new=old.replace(guard,'''// Thor's Cape revision has PP0 on INTF1 and its secondary disconnected.
		// Keep other Cape revisions and routes outside the read-only observation.
		const bool capePp0 = phase.revision == 0x80050000u &&
		    intf == map.mdss + kThorIntfOffset[0] && phase.mux == 0x000f0000u;
		if (!capePp0 && (phase.revision & 0xffff0000u) != 0x80010000u) return;''')
dest=w/'cape-pp';dest.mkdir(exist_ok=True);(dest/'MiniIOMobileFramebuffer.cpp').write_text(new)
(w/'thor-cape-pp0-observation.patch').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),'a/'+rel,'b/'+rel)))
t=(w.parent/'v226-pp-work/test.in.cpp').read_text()
t=t.replace('0x6a000','0x36000').replace('kThorCtlIntfActive=12,kThorCtlFetchActive=16,kThorIntfAutorefresh=0x2c0,kThorIntfFrameCount=0x2b8','kThorCtlIntfActive=0xf4,kThorCtlFetchActive=0xfc,kThorIntfAutorefresh=0x2b4,kThorIntfFrameCount=0xac')
key=' puts("PASS '
assert t.count(key)==1
t=t.replace(key,''' for (auto rev : {0x80050000u, 0x80050001u, 0x80060000u}) {
  for (auto route : {0x000f0000u, 0x10000u, 0x000f0001u, 0x000f000fu}) {
   reset(route,rev);p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);
   const bool ok=rev==0x80050000u && route==0x000f0000u;
   assert(p.doneMask==(ok?0x100u:0u) && total==(ok?5:2));
   if(ok){assert(p.doneBank==1 && p.doneLevel==0x100 && p.doneEnable==0);}
  }
 }
 reset(0xf0000,0x80050000);race=true;p={};ThorDpuPhaseAudit::readPpDone(map,intf,p);assert(!p.doneMask);
 reset(0xf0000,0x80050000);regs[intf+0x1000+0x25c]=0xf0000;p={};ThorDpuPhaseAudit::readPpDone(map,intf+0x1000,p);assert(!p.doneMask && total==2);
 reset(0xf0000,0x80050000);regs[mdp+0x10]=regs[mdp+0x14]=0;ThorScanoutSnapshot snap={};assert(!strcmp(thorScanoutSnapshot(map,snap,true),"sampled"));assert(snap.ppSample && snap.pp.doneMask==0x100 && snap.pp.doneLevel==0 && snap.pp.doneEnable==0);
 puts("PASS production 8.5 Cape single-PP0 observation, exact mux + revision + INTF1, unknown revision/routes/racing mux, masked and disabled indication");
 puts("PASS ''')
(dest/'test.in.cpp').write_text(t);(dest/'test.py').write_text((w.parent/'v226-pp-work/test.py').read_text())
subprocess.run(['python3',str(dest/'test.py')],check=True)
cmdsrc=(w/'stage.py').read_text().split('db = next',1)[1]
cmdsrc=cmdsrc.replace("str(work/'MiniIOMobileFramebuffer.cpp')","str(dest/'MiniIOMobileFramebuffer.cpp')").replace("str(work/'MiniIOMobileFramebuffer.cpo')","str(dest/'MiniIOMobileFramebuffer.cpo')").replace("str(work/('compile.'+ext))","str(dest/('compile.'+ext))").replace("(work/'compile.log')","(dest/'compile.log')").replace("(work/'compile.status')","(dest/'compile.status')")
work=w;build=b;src=b/'.cache/xnu-work'/rel;exec('db = next'+cmdsrc)
