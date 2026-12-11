#include <cassert>
#include <cstdio>
#include <cstring>
#include <vector>
#include "ThorModemCmdDb.h"
using Blob = std::vector<uint8_t>;
constexpr size_t entry = 144, aux = 144 + 1024;
static void put16(Blob &b, size_t p, unsigned n) {
    b.at(p) = n; b.at(p + 1) = n >> 8;
}
static void put32(Blob &b, size_t p, unsigned n) {
    put16(b, p, n); put16(b, p + 2, n >> 16);
}
static Blob valid() {
    Blob b(kThorCmdDbBytes);
    put32(b,0,1); put32(b,4,0x0c0330db);
    put16(b,8,5); put16(b,12,1024); put16(b,14,6);
    for (unsigned i=0;i<6;++i) {
        const size_t pos=entry+24*i, a=aux+8*i;
        std::memcpy(b.data()+pos,kThorModemBcmNames[i],8);
        put32(b,pos+16,0x50000+i*4); put16(b,pos+20,8); put16(b,pos+22,8*i);
        put32(b,a,1000000+i); put16(b,a+4,32+i); b[a+6]=4+i;
    }
    return b;
}
int main() {
    ThorModemBcmPaths result{};
    auto check = [&](const Blob &b, ThorModemCmdStatus expected, unsigned mask) {
        result.present = 0xbeef;
        assert(thorModemReadBcmPaths(b.data(),b.size(),result)==expected);
        assert(result.present==mask);
    };
    auto b=valid(); check(b,kThorCmdOk,63);
    for (unsigned i=0;i<6;++i) {
        const auto &r=result.resources[i];
        assert(r.address==0x50000+4*i && r.unit==1000000+i && r.width==32+i && r.vcd==4+i);
    }
    put16(b,14,2); check(b,kThorCmdMissing,kThorRprocDdrMask);
    b=valid(); b[entry] = 'x'; check(b,kThorCmdMissing,62);
    b=valid(); put32(b,aux,0); put16(b,aux+4,0); check(b,kThorCmdOk,63);
    assert(result.resources[0].unit==1 && result.resources[0].width==1);
    b=valid(); put32(b,0,2); check(b,kThorCmdInvalid,0);
    b=valid(); b.resize(64); check(b,kThorCmdInvalid,0);
    b=valid(); put16(b,8,4); check(b,kThorCmdInvalid,0);
    b=valid(); put32(b,entry+16,0x4000a); check(b,kThorCmdInvalid,0);
    b=valid(); put16(b,entry+20,7); check(b,kThorCmdInvalid,0);
    b=valid(); put16(b,12,0); check(b,kThorCmdInvalid,0);
    b=valid(); put16(b,12,65535); put16(b,entry+22,65535); check(b,kThorCmdInvalid,0);
    b=valid(); put16(b,14,65535); check(b,kThorCmdInvalid,0);
    b=valid(); std::memcpy(b.data()+entry+24,b.data()+entry,8); check(b,kThorCmdDuplicate,0);
    b=valid(); put32(b,entry+24+16,0x50000); check(b,kThorCmdDuplicate,0);
    b=valid(); std::swap_ranges(b.begin()+entry,b.begin()+entry+24,b.begin()+entry+24*5); check(b,kThorCmdOk,63);
    assert(result.resources[5].address==0x50014 && result.resources[0].address==0x50000);
    b=valid(); std::memcpy(b.data()+entry+24*5,kThorModemBcmNames[4],8); check(b,kThorCmdDuplicate,0);
    puts("PASS Waipio rproc_ddr/crypto_ddr descriptors, subset, reversed order, zero factors and malformed CMD DB cases");
}
