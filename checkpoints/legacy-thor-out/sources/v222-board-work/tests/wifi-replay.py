from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[1];out=root.parent
ufs=root/'device/drivers/NativeUfs'; build=root/'build'
previous=out/'v220-cell-work/tests/replay.cpp'
p=previous.read_text()
p=p[:p.index('static CC_SHA256_CTX hash;')]
p=p.replace('#include "probe.inc"', '''#include "ThorWifiFirmware.h"
#include "probe.inc"''')
p+='''int main(int argc,char **argv) {
    assert(argc==3);
    int fd=open(argv[1],O_RDONLY);assert(fd>=0);
    image=(uint8_t*)mmap(nullptr,kModemFirmwareSlotBytes,PROT_READ|PROT_WRITE,MAP_PRIVATE,fd,0);
    assert(image!=MAP_FAILED);close(fd);
    ModemFirmwareProbe probe{};probe.slot=0;probe.readBudget=2048;modemFirmwareResetReads(probe);
    ThorModemFat::Volume v{};v.read=modemFirmwareSlotRead;v.context=&probe;v.bytes=kModemFirmwareSlotBytes;
    assert(v.open(probe.fatScratch));ThorModemFat::File files[ThorWifiFirmware::blobCount]{};
    assert(!ThorWifiFirmware::find(v,probe.fatScratch,files));
    uint16_t imageDir=0,qca=0;
    assert(ThorModemFat::imageDirectory(v,probe.fatScratch,imageDir));
    assert(ThorModemFat::visitDirectory(v,imageDir,probe.fatScratch,[&](const char *name,const uint8_t *entry){
        if(!strcmp(name,"QCA6490"))qca=ThorModemFat::read16(entry+26);
        return true;
    }));assert(qca);
    auto cycle=[&](uint16_t c){
        for(int i=0;i!=2;++i){
            auto *entry=image+v.fatOffset+i*v.fatBytes+c*2;entry[0]=c;entry[1]=c>>8;
        }
    };
    const char *m=argv[2];
    if(!strcmp(m,"digest"))image[v.clusterOffset(files[1].cluster)]^=0x80;
    if(!strcmp(m,"mirror"))image[v.fatOffset+v.fatBytes+files[0].cluster*2]^=1;
    if(!strcmp(m,"cycle"))cycle(qca);
    if(!strcmp(m,"missing") || !strcmp(m,"duplicate") || !strcmp(m,"size")){
        uint8_t *found=nullptr, *spare=nullptr;
        uint16_t current=qca; uint8_t *previous=nullptr;
        while(v.valid(current)){
            auto *p=image+v.clusterOffset(current);
            for(unsigned off=0;off<v.clusterBytes;off+=32){
                auto *row=p+off;
                if(!row[0]) {spare=row;break;}
                if(previous && (row[11]&0x1f)!=0x0f && ThorModemFat::read16(row+26)==files[1].cluster)
                    found=row;
                previous=row;
            }
            if(spare) break;
            assert(v.next(current,current));
        }
        assert(found && spare && found>image+32);
        if(!strcmp(m,"missing"))found[0]=0xe5;
        if(!strcmp(m,"size"))found[28]^=2;
        if(!strcmp(m,"duplicate")){assert(found[-32]==0x41);memcpy(spare,found-32,64);}
    }
    if(!strncmp(m,"reg-",4)) {
        ThorModemFat::File generic{};uint8_t *row=nullptr;
        assert(ThorModemFat::visitDirectory(v,qca,probe.fatScratch,[&](const char *name,const uint8_t *ent){
            if(!strcmp(name,"REGDB.BIN"))generic={ThorModemFat::read16(ent+26),ThorModemFat::read32(ent+28)};
            return true;
        }));
        assert(generic.size==files[2].size && generic.cluster!=files[2].cluster);
        uint16_t cur=qca;
        while(v.valid(cur) && !row) {
            auto *p=image+v.clusterOffset(cur);
            for(unsigned off=0;off<v.clusterBytes;off+=32) {
                auto *r=p+off;
                if(r[11]!=0x0f && ThorModemFat::read16(r+26)==files[2].cluster && ThorModemFat::read32(r+28)==files[2].size) {
                    assert(off>=64);row=r;break;
                }
            }
            assert(v.next(cur,cur));
        }
        assert(row && row[-64]==0x42 && row[-32]==1);
        if(!strcmp(m,"reg-same-size")) {row[26]=generic.cluster;row[27]=generic.cluster>>8;}
        if(!strcmp(m,"reg-short-csum")){row[0]^=1;}
        if(!strcmp(m,"reg-frag-csum")){row[-32+13]^=1;}
        if(!strcmp(m,"reg-order")){row[-64]=0x41;}
        if(!strcmp(m,"reg-fragment")){row[-32]=0xe5;}
        if(!strcmp(m,"reg-terminator")){row[-32+1]=0;row[-32+2]=0;}
        if(!strcmp(m,"reg-padding")){row[-64+30]=2;}
        if(!strcmp(m,"reg-generic-corrupt")){image[v.clusterOffset(generic.cluster)]^=1;}
    }
    if(!strcmp(m,"timeout"))now=1000;
    if(!strcmp(m,"io"))failAt=commands+70;
    thorWifiFirmwareVerify(probe);return 0;
}'''
(build/'wifi-replay.cpp').write_text(p)
s=(ufs/'ModemFirmwareAccess.h').read_text()
def cut(a,b):return s[s.index(a):s.index(b)]
(build/'probe.inc').write_text(cut('struct ModemFirmwareProbe','static int modemFirmwareGptVerifyLocked')+
    cut('static void modemFirmwareResetReads','static bool modemFirmwareSha384Matches')+
    cut('constexpr unsigned kThorWifiVerifySeconds','static void modemFirmwareFullVerify'))
exe=build/'wifi-replay'
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-Wall','-Wno-deprecated-declarations','-Wno-unused-variable','-Wno-unused-function','-g','-O1','-fsanitize=address,undefined','-I'+str(ufs),'-I'+str(build),str(build/'wifi-replay.cpp'),'-o',str(exe)],check=True)
for mode,expected in [('normal','stock-match'),('digest','content-mismatch'),('mirror','chain-read'),('cycle','qca-entries'),('missing','missing-file'),('size','qca-entries'),('duplicate','qca-entries'),('timeout','deadline'),('io','chain-read'), ('reg-same-size','content-mismatch'), ('reg-short-csum','missing-file'), ('reg-frag-csum','missing-file'), ('reg-order','missing-file'), ('reg-fragment','missing-file'), ('reg-terminator','missing-file'), ('reg-padding','missing-file'), ('reg-generic-corrupt','stock-match')]:
    log=subprocess.check_output([str(exe),str(out/'v174-firmware-evidence/stock-modem-a.fat16'),mode],text=True).strip()
    print(mode,log,flush=True);assert 'firmware='+expected+' ' in log
    if mode=='normal':assert 'verified=3' in log
print('17 stock and fault-injection cases passed')
