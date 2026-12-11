from pathlib import Path
import ast,subprocess
p=Path(__file__).resolve().parent.parent
prev=p.parent/'v166-gpu-staging/test-cache.py'
tree=ast.parse(prev.read_text())
globals_={}
for node in tree.body:
    if isinstance(node,ast.FunctionDef) and node.name=='cache_code':exec(compile(ast.Module([node],[]),str(prev),'exec'),globals_)
    if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) and node.targets[0].id in ('prefix','main'):globals_[node.targets[0].id]=ast.literal_eval(node.value)
def extract(side,name,start,stop):
    code=(p/side/'submit'/name).read_text()
    return code[code.index(start):code.index(stop,code.index(start))]
s=globals_['prefix']+'\n'
for side,ns in [('base','old'),('candidate','patched')]:
    s+='namespace '+ns+' {\n'+globals_['cache_code'](p/side/'submit/NativeAdrenoCpu.cpp')+'\n}\n'
header=p.parent/'v217-unified/device/drivers/PongAdreno/submit/NativeAdrenoVmAlias.h'
s+='#include "'+str(header)+'"\n'
attach=extract('candidate','NativeAdrenoMemory.h','struct NativeAdrenoTaskPages {','struct NativeAdrenoCpuState')
s+='class IOMemoryDescriptor;\n'+attach+'\n'
s+='''
#include <cstdio>
#include <random>
#include <chrono>
static unsigned orderAllocations=0;
static bool failAllocation=false;
#define IONewData(T,n) (++orderAllocations,failAllocation?nullptr:new T[n])
#define IODeleteData(p,T,n) delete[] p
'''
baseline=extract('base','NativeAdrenoMemory.cpp','static bool canMaintainImportInParallel','#endif')
disjoint=extract('candidate','NativeAdrenoMemory.cpp','static bool importSpansDisjoint','#endif')
plan=extract('candidate','NativeAdrenoMemory.cpp','    // Serial maintenance visits','    if(bytes==5888')
s+=baseline+disjoint+'\nusing patched::NativeAdrenoParallelCacheWorkerReady;\nstatic void preparePlan(NativeAdrenoTaskPages &pages,size_t aliasPages){\n    size_t bytes=pages.bytes;\n'+plan+'}\n'
orig=globals_['main']
orig=orig.replace('op,prepared);','op,prepared,false);')
orig=orig.replace('NativeAdrenoCleanInvalidate,0)==0);','NativeAdrenoCleanInvalidate,0,false)==0);').replace('NativeAdrenoCleanInvalidate,bytes)==0);','NativeAdrenoCleanInvalidate,bytes,true)==0);')
inject='''
    NativeAdrenoTaskPages pages{};
    pages.spans=spans.data();
    pages.span_count=spans.size();
    pages.bytes=bytes;
    auto policy=[&](size_t aliases,bool prepared,bool disjoint,unsigned added){
        const auto before=orderAllocations;
        preparePlan(pages,aliases);
        assert(pages.prepared_cache==prepared && pages.parallel_cache==disjoint &&
               orderAllocations-before==added);
    };
    assert(!patched::NativeAdrenoParallelCacheWorkerReady());
    policy(spans.size(),true,false,0);
    policy(spans.size()-1,false,false,0);
    pages.bytes=2*4096;
    policy(2,false,false,0);
    pages.bytes=bytes;
    auto duplicate=spans;
    duplicate[500].physical=duplicate[25].physical;
    duplicate[500].aperture=duplicate[25].aperture;
    pages.spans=duplicate.data();
    assert(!canMaintainImportInParallel(pages,spans.size()));
    policy(spans.size(),true,false,0);
    for(auto op:{NativeAdrenoClean,NativeAdrenoCleanInvalidate,NativeAdrenoInvalidate}){
        compare(duplicate,0,bytes,op,bytes);
        compare(duplicate,4096*25,4096*500,op,bytes);
    }
    const bool serialAtImport=pages.parallel_cache;
    assert(!serialAtImport);
'''
orig=orig.replace('    assert(patched::NativeAdrenoStartParallelCacheWorker());',inject+'''
    assert(patched::NativeAdrenoStartParallelCacheWorker());
    assert(patched::NativeAdrenoParallelCacheWorkerReady());
    reset();
    assert(patched::NativeAdrenoMaintainPhysicalSpans(duplicate.data(),duplicate.size(),0,bytes,
        NativeAdrenoClean,bytes,serialAtImport)==0);
    assert(!pending);
    policy(spans.size(),true,false,1);
    policy(spans.size()-1,false,false,0);
    pages.spans=spans.data();
    policy(spans.size(),true,true,1);
    failAllocation=true;
    policy(spans.size(),true,false,1);
    failAllocation=false;
''')
s+=orig
f=p/'tests/cache.cpp';f.write_text(s)
for flags in [['-O2','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
    subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror',*flags,str(f),'-o',str(p/'build/test-cache')],check=True)
    subprocess.run([str(p/'build/test-cache')],check=True)
print('PASS exact baseline and candidate page/CMO and bounded DSB traces, all three operations, fragmented, contiguous, duplicate PA, generic fallback, invalid/partial ranges and absent aliases')
print('PASS worker disabled/late worker/overlap/failed sort allocation, opt-in assisted and local completion')
