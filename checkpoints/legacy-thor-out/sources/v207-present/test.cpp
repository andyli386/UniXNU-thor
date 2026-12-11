#include <cassert>
#include <cstdint>
#include <cstddef>
#include <vector>
#include <cstdio>
#include <thread>
#include "photo.inc"
static unsigned checks;
#define T(x) do{++checks;assert(x);}while(0)
int main()
{
	ThorPhotosSampleBudget budget;
	T(!budget.select(0,1500000,1500001));
	thor_photos_role_observed(313,true,1562604779);
	uint64_t active=__atomic_load_n(&gThorPhotosRole,__ATOMIC_ACQUIRE);
	T(uint32_t(active)==313 && active>>32==1562604);
	T(!budget.select(active,1562604778,1562605000));
	T(!budget.select(active,1562605999,1562604000));
	T(!budget.select(active,1562605999,1565105000));
	unsigned records=0;
	for(unsigned i=1;i<=65;i++){
		auto n=budget.select(active,1562605999+i*8000,1562606400+i*8000);
		T(n==((i<=4 || (i<=64 && i%8==0))?i:0));if(n)++records;
	}
	T(records==12);
	thor_photos_role_observed(313,true,1564904000);T(gThorPhotosRole==active);
	thor_photos_role_observed(300,false,1565000000);T(gThorPhotosRole==active);
	thor_photos_role_observed(313,false,1567046491);T(!uint32_t(gThorPhotosRole));
	T(!budget.select(gThorPhotosRole,1567100000,1567101000));
	thor_photos_role_observed(509,true,1855635563);T(uint32_t(gThorPhotosRole)==509);
	T(budget.select(gThorPhotosRole,1855637000,1855637010)==1);
	auto saved=gThorPhotosRole;
	thor_photos_role_observed(313,false,1855638000);T(gThorPhotosRole==saved);
	thor_photos_role_observed(313,true,1567046491);T(gThorPhotosRole==saved);
	thor_photos_role_observed(509,false,1896769553);
	thor_photos_role_observed(509,true,1896910641);
	T(budget.select(gThorPhotosRole,1896912040,1896912070)==1);
	for(unsigned i=4;i<=8;i++){
		uint64_t us=1896910641+uint64_t(i)*10000;
		thor_photos_role_observed(509,false,us);
		thor_photos_role_observed(509,true,us+1000);
		T(budget.select(gThorPhotosRole,us+3000,us+3100)==(i<=6));
	}
	T(budget.activations==6);
	for(unsigned srcStride:{5760u,5888u}){
		std::vector<uint32_t> src(3200*srcStride/4),dst(3200*1440);
		for(unsigned y=0;y<3200;++y)for(unsigned x=0;x<1440;++x){
			auto rgb=(y*2111+x*19191)&0xffffffu;
			src[y*srcStride/4+x]=rgb;dst[y*1440+x]=rgb|0xff000000u;
		}
		auto srcBytes=reinterpret_cast<const uint8_t*>(src.data());
		auto dstBytes=reinterpret_cast<const uint8_t*>(dst.data());
		for(unsigned kind=0;kind<5;kind++){
			ThorPhotosTopSample p;
			p.observe(srcBytes,srcStride,nullptr,0);
			unsigned si=127*srcStride/4+48,di=127*1440+48;
			uint32_t so=src[si],de=dst[di];
			if(kind==1)dst[di]^=1; // scanout-only mismatch
			if(kind==2)src[si]^=1; // source changed since entry
			if(kind==3){src[si]^=1;dst[di]^=1;} // presenter agrees with new source
			if(kind==4)dst[di]^=0xff000000u;
			p.observe(srcBytes,srcStride,dstBytes,5760);
			T(p.changed==(kind==2||kind==3));T(p.mismatch==(kind==1||kind==2));
			src[si]=so;dst[di]=de;
		}
	}
	gThorPhotosRole=0;
	std::thread early([]{ for(unsigned i=1;i<1000;++i)thor_photos_role_observed(11,i%2,uint64_t(i)*10000);});
	std::thread late([]{thor_photos_role_observed(12,true,20000000);});
	early.join();late.join();T(uint32_t(gThorPhotosRole)==12);
	std::printf("PASS: %u assertions, 2 native row strides, 5 source/scanout faults, foreground races, cap and actual Photos roles\n",checks);
}
