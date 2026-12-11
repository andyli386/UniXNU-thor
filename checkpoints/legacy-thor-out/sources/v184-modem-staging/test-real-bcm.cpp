#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
#include "ThorModemCmdDb.h"
int main(int argc, char **argv) {
    assert(argc == 2); FILE *f=fopen(argv[1],"rb"); assert(f);
    std::vector<uint8_t> image(kThorCmdDbBytes); assert(fread(image.data(),image.size(),1,f)==1 && !fclose(f));
    ThorModemBcmPaths result{}; assert(thorModemReadBcmPaths(image.data(),image.size(),result)==kThorCmdOk);
    assert(result.present==kThorCryptoDdrMask);
    for(unsigned i=0;i<6;++i) {
        auto &v=result.resources[i];
        printf("%s 0x%x %u %u %u\n",kThorModemBcmNames[i],v.address,v.unit,v.width,v.vcd);
    }
}
