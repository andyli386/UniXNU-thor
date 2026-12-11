from pathlib import Path
import difflib
root=Path(__file__).resolve().parent
base=root/'base/drivers/PongPower'; out=root/'candidate/drivers/PongPower';
def changed(file,before,after):
    p=out/file
    s=p.read_text(); assert s.count(before)==1,(file,before)
    p.write_text(s.replace(before,after))
changed('QcomSmem.h','uint32_t part, items[3];','uint32_t part, items[3], present, blocker, sizes[5];')
changed('ThorAdspCold.inc','// free-mark store publishes 429, 478 and 479 together. Never adopt old items.','// free-mark store publishes missing AP items. An inherited AP item is reused\n// only if uncached and byte-for-byte cold. Peer-owned items are never adopted.')
changed('ThorAdspCold.inc','int qcom_smem_adsp_prepare_cold(','''/* A valid AP hand-off has exactly the same contents as a fresh publication.
 * No inherited byte is cleared or rewritten. In particular, refuse every
 * FIFO cursor, pending payload, restart flag, nonzero STOP or unused entry. */
static int adsp_idle_ap_item(const QcomSmem *s, unsigned slot, uint32_t at)
{
    uint32_t start=0;
    if (slot==0) {
        if (rd(s,at)!=QCOM_SMP2P_MAGIC || rd(s,at+4)!=QCOM_SMP2P_VERSION ||
            rd(s,at+8)!=(2u<<16) || rd(s,at+12)!=(1u<<16|QCOM_SMP2P_MAX_ENTRIES) ||
            rd(s,at+16) || !mss_signal_name(s,at+20,"master-kernel") ||
            rd(s,at+32)!=(uint32_t)'l') return 0;
        start=36;
    }
    for (uint32_t off=start;off<adsp_sizes[slot];off+=4)
        if (rd(s,at+off)) return 0;
    return 1;
}

int qcom_smem_adsp_prepare_cold(''')
changed('ThorAdspCold.inc','''    const uint16_t ids[]={443,480,429,478,479};
    uint32_t at=0, length=0;
    for (unsigned i=0;i<5;++i) {
        rc=qcom_smem_find_stable(s,&p,ids[i],&at,&length);
        if (rc!=QcomSmemMissing) return rc ? rc : QcomSmemExists;
    }
    uint32_t free=rd(s,p.offset+12), cached=rd(s,p.offset+16), needed=0;
    for (unsigned i=0;i<3;++i) needed+=ENTRY+align_up(adsp_sizes[i],8);''','''    const uint16_t ids[]={429,478,479,443,480};
    uint32_t free=rd(s,p.offset+12), cached=rd(s,p.offset+16), needed=0;
    uint32_t offsets[5]={0};
    owner->present=owner->blocker=0;
    for (unsigned i=0;i<5;++i) {
        uint32_t length=0;
        rc=qcom_smem_find_stable(s,&p,ids[i],&offsets[i],&length);
        if (rc!=0 && rc!=QcomSmemMissing) return rc;
        owner->sizes[i]=length;
        if (rc==0) owner->present|=1u<<i;
    }
    for (unsigned i=3;i<5;++i) {
        if (owner->present & (1u<<i)) { owner->blocker=ids[i]; return QcomSmemExists; }
    }
    for (unsigned i=0;i<3;++i) {
        if (!(owner->present & (1u<<i))) {
            needed+=ENTRY+align_up(adsp_sizes[i],8);
            continue;
        }
        uint32_t at=0,length=0;
        if (owner->sizes[i]!=adsp_sizes[i] ||
            find_mss_uncached(s,&p,free,ids[i],&at,&length) ||
            at!=offsets[i] || length!=adsp_sizes[i] || !adsp_idle_ap_item(s,i,at)) {
            owner->blocker=ids[i]; return QcomSmemExists;
        }
    }''')
changed('ThorAdspCold.inc','''    QcomAdspColdOwner fresh={p.offset,{0,0,0}};
    uint32_t next=free;
    for (unsigned i=0;i<3;++i) {''','''    QcomAdspColdOwner fresh=*owner;
    fresh.part=p.offset;
    uint32_t next=free;
    for (unsigned i=0;i<3;++i) {
        if (fresh.present & (1u<<i)) { fresh.items[i]=offsets[i]; continue; }''')
p=out/'ThorAdspCold.inc';s=p.read_text();start=s.index('    const uint32_t out=fresh.items[0];');end=s.index('    *owner=fresh;',start);segment=s[start:s.index('    qcom_smem_write32(s,p.offset+12,next);',start)];s=s[:start]+'    if (!(fresh.present & 1)) {\n'+''.join('    '+l for l in segment.splitlines(keepends=True))+'    }\n    if (next!=free) qcom_smem_write32(s,p.offset+12,next);\n'+s[end:];p.write_text(s)
changed('ThorBatterySource.cpp','    IOLog("THOR BATTERY V226: prepared-cold-edge=%d\\n",rc);','''    IOLog("THOR ADSP EDGE V227: present=%#x blocker=%u sizes=%u/%u/%u/%u/%u\\n",
          coldOwner.present,coldOwner.blocker,coldOwner.sizes[0],coldOwner.sizes[1],
          coldOwner.sizes[2],coldOwner.sizes[3],coldOwner.sizes[4]);
    IOLog("THOR BATTERY V226: prepared-cold-edge=%d\\n",rc);''')
outpatch=[]
for f in ['QcomSmem.h','ThorAdspCold.inc','ThorBatterySource.cpp']:
    name='drivers/PongPower/'+f
    outpatch.extend(difflib.unified_diff((base/f).read_text().splitlines(keepends=True),(out/f).read_text().splitlines(keepends=True),fromfile='a/'+name,tofile='b/'+name))
(root/'0001-adsp-pristine-ap-handoff.patch').write_text(''.join(outpatch))
