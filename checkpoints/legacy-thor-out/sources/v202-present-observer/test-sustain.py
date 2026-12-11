from pathlib import Path
p=Path('regression.py')
s=p.read_text()
def rep(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
rep('u32& normalBudget,u32& burstBudget) {','u32& normalBudget,u32& burstBudget,u64* last=nullptr) {')
rep('u32& gBurstFrameReceipts=burstBudget;','u64 localLast=0; u64& fThorLastCpuFrameReceipt=last?*last:localLast;\nu32& gBurstFrameReceipts=burstBudget;')
old='auto r=candidate(m,f,frame,drawn,touch,budget,z);'
rep(old,'u64 last=drawn; auto r=candidate(m,f,frame,drawn,touch,budget,z,&last);')
rep('unsigned count=0;', 'unsigned count=0; u64 last=0;')
rep('100000,100000,n,z);','100000,100000,n,z,&last);')
rep('ck(count==2048&&n==2048&&z==0);',r'''ck(count==2048&&n==2048&&z==0&&last==100000);
 // After the detailed budget, simulate 5 minutes of constant input at 120 Hz.
 count=0; u64 previous=last;
 for(unsigned i=0;i<36000;i++) {
  u64 now=100000+(u64)i*1000000/120;
  auto r=candidate(b,good,i,now,now,n,z,&last);
  if(r.fingerprint){ck(now-previous>=1000000&&r.receipt&&last==now);previous=now;count++;}
 }
 ck(count==299&&n==2048&&z==0);
 const u64 after=last;
 // A long idle never emits, and unqualified samples do not reserve a slot.
 for(unsigned i=0;i<10000;i++){
  u64 now=after+1100000+i*10000;
  auto r=candidate(b,good,i,now,after,n,z,&last);
  ck(!r.receipt&&!r.fingerprint&&last==after);
 }
 auto at=[&](Mode mode,Frame surface,u64 now,bool want) {
  auto r=candidate(mode,surface,4,now,now,n,z,&last);
  ck(r.receipt==want&&r.fingerprint==want);
 };
 u64 time=after+120000000;
 m=b;m.desktop=false;at(m,good,time,false);
 m=b;m.queue=false;at(m,good,time,false);
 m=b;m.gpu=true;at(m,good,time,false);
 m=b;m.layers=3;at(m,good,time,false);
 m=b;m.burst=true; m.desktop=false;at(m,good,time,false);
 m=b;m.memlog=false;at(m,good,time,false);
 f=good;f.linear=false;at(b,f,time,false);
 f=good;f.rect[0]=1;at(b,f,time,false);
 ck(last==after);
 at(b,good,time,true); at(b,good,time+999999,false); at(b,good,time+1000000,true);
 ck(n==2048&&z==0&&last==time+1000000);
 // Even hardware-presenter frames that use a CPU copy retain their old cap.
 m=b;m.cadence=true; at(m,good,time+10000000,false);
 std::printf("Sparse CPU control: %u samples over five further minutes at 120 fps; 0 during 10000 idle frames; resumed after inactivity.\n", count);'''.replace('\\n','\n') if False else r'''ck(count==2048&&n==2048&&z==0&&last==100000);
 count=0; u64 previous=last;
 for(unsigned i=0;i<36000;i++) {
  u64 now=100000+(u64)i*1000000/120;
  auto r=candidate(b,good,i,now,now,n,z,&last);
  if(r.fingerprint){ck(now-previous>=1000000&&r.receipt&&last==now);previous=now;count++;}
 }
 ck(count==299&&n==2048&&z==0);
 const u64 after=last;
 for(unsigned i=0;i<10000;i++){
  u64 now=after+1100000+i*10000;
  auto r=candidate(b,good,i,now,after,n,z,&last);
  ck(!r.receipt&&!r.fingerprint&&last==after);
 }
 auto at=[&](Mode mode,Frame surface,u64 now,bool want) {
  auto r=candidate(mode,surface,4,now,now,n,z,&last);
  ck(r.receipt==want&&r.fingerprint==want);
 };
 u64 time=after+120000000;
 m=b;m.desktop=false;at(m,good,time,false);
 m=b;m.queue=false;at(m,good,time,false);
 m=b;m.gpu=true;at(m,good,time,false);
 m=b;m.layers=3;at(m,good,time,false);
 m=b;m.burst=true; m.desktop=false;at(m,good,time,false);
 m=b;m.memlog=false;at(m,good,time,false);
 f=good;f.linear=false;at(b,f,time,false);
 f=good;f.rect[0]=1;at(b,f,time,false);
 ck(last==after);
 at(b,good,time,true); at(b,good,time+999999,false); at(b,good,time+1000000,true);
 ck(n==2048&&z==0&&last==time+1000000);
 m=b;m.cadence=true; at(m,good,time+10000000,false);
 std::printf("Sparse CPU control: %u samples over five further minutes at 120 fps; 0 during 10000 idle frames; resumed after inactivity.\n", count);''')
rep('software-mode fingerprint total %u/10000; burst %u.','first-window software fingerprints 2048/10000; sustain %u; burst %u.')
p.write_text(s)
