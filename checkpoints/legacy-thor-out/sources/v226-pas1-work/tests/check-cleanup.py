from pathlib import Path
import subprocess
p=Path(__file__).resolve().parents[1];src=(p/'device/drivers/PongPower/ThorPas1Kernel.inc').read_text()
finish=src[src.index('    void finish(bool live)'):src.index('\n};\nstatic void pasStartAdsp')]
fixture=r'''
#include <cassert>
#include <cstdio>
struct Args {unsigned fn, count,a,b,c;};
constexpr unsigned QCOM_SCM_PAS_SHUTDOWN=6, QCOM_SCM_SVC_PIL=2, QCOM_SCM_VAL=0;
unsigned qcom_scm_fn(unsigned s,unsigned n){return s*256+n;}
unsigned qcom_scm_args(unsigned n,unsigned,unsigned,unsigned){return n;}
void IOLog(const char*,...){}
struct Memory {bool completed{},released{}; void complete(){assert(!completed);completed=true;} void release(){assert(!released);released=true;}};
struct Ops {
    bool initIssued{},loadActive{},authConfirmed{},uncertain{},prepared{};
    Memory *descriptor{},*ipcc{};
    unsigned shutdown=0,off=0,restore=0;
    bool shutdownAccept=true,shutdownPending=false;
    bool command(unsigned id, Args a){
        assert(!shutdown && id==6 && a.a==1 && a.fn==518 && a.count==1);
        ++shutdown;uncertain=shutdownPending;return shutdownAccept && !uncertain;
    }
    const char *thorAossRequest(const char *,bool &sent){++off;sent=true;return nullptr;}
    void releaseProxy(){++restore;}
'''
main=r'''
};
int main() {
    for(unsigned mode=0;mode<8;++mode) {
        Ops o; Memory meta,ipcc;
        o.descriptor=&meta;o.ipcc=&ipcc;o.prepared=true;
        o.initIssued=(mode>=2);
        o.loadActive=(mode>=1);
        o.authConfirmed=(mode>=4);
        o.uncertain=(mode==3);
        o.shutdownAccept=(mode!=5);
        o.shutdownPending=(mode==6);
        bool live=(mode==7);
        o.finish(live);
        assert(o.shutdown==unsigned(mode>=4 && mode<=6));
        assert(o.restore==unsigned(mode==1 || mode==2 || mode==4));
        assert(o.off==o.restore);
        assert(meta.released==(mode<2) && meta.completed==meta.released);
        assert(ipcc.released);
    }
    puts("PASS 8 production cleanup cases: no premature OFF or SCM call after unknown completion, confirmed/failed shutdown, initial rollback, live handoff, metadata lifetime");
}
'''
f=p/'build/cleanup.cpp';f.write_text(fixture+finish+main)
exe=p/'build/cleanup'
subprocess.run(['xcrun','clang++','-std=c++17','-arch','arm64','-fsanitize=address,undefined',str(f),'-o',str(exe)],check=True)
print(subprocess.check_output([exe],text=True).strip())
