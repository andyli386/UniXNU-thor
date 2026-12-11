from pathlib import Path
import subprocess,json
out=Path(__file__).absolute().parent
root=out.parent
deployed=(root/'v212-turnip-waitany/candidate/tu_knl_darwin.cc').read_text()
def function(src,signature):
 i=src.index(signature);return src[i:src.index('\n}',i)+2]
fixture=(root/'v212-turnip-waitany/test-candidate.cc').read_text().split('int main(int argc',1)[0]
for name in ('darwin_sync_wait','vk_darwin_sync_wait_many'):
 assert function(deployed,'static VkResult\n'+name+'(') in fixture
fixture+=r'''
int main() {
    tu_device device;
    for (auto astate : {DARWIN_SYNC_UNSIGNALED,DARWIN_SYNC_FENCE,DARWIN_SYNC_SIGNALED}) {
        for (auto bstate : {DARWIN_SYNC_UNSIGNALED,DARWIN_SYNC_FENCE,DARWIN_SYNC_SIGNALED}) {
            vk_darwin_sync a{{},astate,target}, b{{},bstate,target+1};
            vk_sync_wait waits[]={{&a.vk},{&b.vk}};
            for(unsigned any : {0u,1u}) {
                auto flags = (vk_sync_wait_flags)(VK_SYNC_WAIT_PENDING | (any?VK_SYNC_WAIT_ANY:0));
                auto actual=vk_darwin_sync_wait_many(&device.vk,2,waits,flags,0);
                bool pa=astate!=DARWIN_SYNC_UNSIGNALED,pb=bstate!=DARWIN_SYNC_UNSIGNALED;
                int expected=((any && (pa||pb)) || (!any && pa && pb))?VK_SUCCESS:VK_TIMEOUT;
                printf("%d %d %d %d %d\n",(int)astate,(int)bstate,any,expected,actual);
            }
        }
    }
}
'''
(out/'pending-contract.cc').write_text(fixture)
exe=out/'pending-contract'
subprocess.run(['xcrun','clang++','-arch','arm64','-std=c++17','-O1','-fsanitize=address,undefined',str(out/'pending-contract.cc'),'-o',exe],check=True)
rows=[]
for line in subprocess.check_output([exe],text=True).splitlines():
 a,b,any,need,result=map(int,line.split());rows.append(dict(a=a,b=b,any=bool(any),expected=need,actual=result))
(out/'pending-contract.json').write_text(json.dumps(rows,indent=2)+'\n')
print('pending-control:',len(rows),'tests;',sum(row['expected']!=row['actual'] for row in rows),'wrong')
