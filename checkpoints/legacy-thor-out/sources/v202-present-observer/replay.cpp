#define main regression_checks
#include "regression.cpp"
#undef main
int main() {
 Mode b{false,true,true,true,true,true,false,false,1};
 Frame good{{0,0,1440,3200},true,1440,3200};
 u32 normal=0,burst=0,recent=0,stale=0;
 unsigned long long now,touch;
 while (std::scanf("%llu %llu",&now,&touch)==2) {
   // Each real pair supplies the driver clock and last input time. Probe all
   // four residues of the *local frame count*, never the CA swap ID.
   unsigned total=0;
   for(unsigned residue=0;residue<4;residue++)
     total+=candidate(b,good,residue,now,touch,normal,burst).fingerprint;
   if(touch&&now>=touch&&now-touch<=90000) {if(total!=1)return 1; ++recent;}
   else {if(total!=0)return 2; ++stale;}
 }
 if(!recent||!stale||burst)return 3;
 std::printf("Hardware V183 input-age replay: %u recent groups (exactly one of four eligible), %u stale groups (zero eligible); software control geometry 1440x3200.\n",recent,stale);
}
