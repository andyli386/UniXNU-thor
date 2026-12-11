#include <pthread.h>
int main(){
  assert(pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE,0)==0);
  using clock=std::chrono::steady_clock;
  static volatile uint64_t sink;
  constexpr size_t maxPages=4600*4;
  void *mem=nullptr;assert(posix_memalign(&mem,4096,4096*maxPages)==0);
  std::vector<size_t> order(maxPages);std::iota(order.begin(),order.end(),0);
  std::mt19937 rng(220);std::shuffle(order.begin(),order.end(),rng);
  std::vector<NativeAdrenoPhysicalSpan> spans;
  for(size_t i=0;i<maxPages;++i)spans.push_back({i*4096,order[i]*4096,4096,uintptr_t(mem)+order[i]*4096});
  for(size_t count:{4500u,4600u,18200u})for(bool dirty:{false,true}){
    std::vector<double> v[2];
    for(size_t k=0;k<130;k++){
      unsigned side=(k/2+k%2)%2;
      if(dirty || k<2) memset(mem,0x37,maxPages*4096);
      asm volatile(""::"r"(mem):"memory");
      uint64_t batches=0; auto start=clock::now();
      auto fn=side?candidate::maintainPhysicalRange:base::maintainPhysicalRange;
      int status=0; size_t wanted=0,at=0;
      for(size_t n:count==18200?std::vector<size_t>{4500,4600,4500,4600}:std::vector<size_t>{count}){
        status|=fn(spans.data()+at,n,0,n*4096,NativeAdrenoCleanInvalidate,batches,true);wanted+=(n+63)/64;at+=n;
      }
      auto done=clock::now();assert(status==0 && batches==wanted);sink+=batches;
      if(k>=8)v[side].push_back(std::chrono::duration<double,std::micro>(done-start).count());
    }
    for(auto &a:v) std::sort(a.begin(),a.end());
    printf("%zu pages, %s pass, median/p95 us baseline %.2f/%.2f candidate %.2f/%.2f\n",count,dirty?"dirty":"clean",v[0][30],v[0][57],v[1][30],v[1][57]);fflush(stdout);
  }
  free(mem);
}
