#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "root-gpt-primitives.h"
#include "ufs/ModemFirmwareBounds.h"
#include "ufs/ModemFirmwareGpt.h"

int main(int argc, char **argv)
{
    assert(argc == 3);
    std::array<uint8_t, 34 * 4096> first{};
    std::array<uint8_t, 33 * 4096> last{};
    auto *f = fopen(argv[1],"rb");
    assert(f && fread(first.data(),1,first.size(),f)==first.size());
    fclose(f);
    f = fopen(argv[2],"rb");
    assert(f && fread(last.data(),1,last.size(),f)==last.size());
    fclose(f);
    ModemFirmwareGptIdentity a{}, b{};
    assert(modemFirmwareGptHeader(first.data()+4096,false,a));
    assert(modemFirmwareGptHeader(last.data()+32*4096,true,b));
    assert(a.tableCrc==b.tableCrc && !memcmp(a.diskGuid,b.diskGuid,sizeof(a.diskGuid)));
    assert(modemFirmwareGptEntries(first.data()+8192,a.tableCrc));
    assert(modemFirmwareGptEntries(last.data()+28*4096,b.tableCrc));
    assert(!memcmp(first.data()+8192,last.data()+28*4096,kModemFirmwareEntryBytes));
    last[32*4096+16]^=1;
    assert(!modemFirmwareGptHeader(last.data()+32*4096,true,b));
    first[8192+6*128+56]^=1; // rename modem_a, even with recomputed CRC
    assert(!modemFirmwareGptEntries(first.data()+8192,rootCrc32(first.data()+8192,kModemFirmwareEntryBytes)));
    assert(modemFirmwareReadAllowed(2,3,false));
    assert(!modemFirmwareReadAllowed(2,4,false));
    assert(!modemFirmwareReadAllowed(5126,1,false));
    assert(modemFirmwareReadAllowed(5126,1,true));
    assert(!modemFirmwareReadAllowed(5125,2,true));
    assert(!modemFirmwareReadAllowed(5126+97279,2,true));
    assert(!modemFirmwareReadAllowed(0,1,true));
    assert(!modemFirmwareReadAllowed(UINT64_MAX,1,true));
    puts("PASS two live Thor GPT copies, corrupt CRC, renamed slot and boundary guards");
}
