#include <cassert>
#include <cstring>
#include <cstdio>
#include <vector>
#include "../device/drivers/PongPower/ThorModemCmdDb.h"

static void put16(uint8_t *p, uint16_t n) {
    p[0] = n & 255;
    p[1] = n >> 8;
}

static void put32(uint8_t *p, uint32_t n) {
    put16(p, n);
    put16(p+2, n >> 16);
}

static std::vector<uint8_t> valid() {
    std::vector<uint8_t> db(kThorCmdDbBytes);
    put32(db.data(), 1);
    put32(db.data()+4, 0x0c0330db);
    put16(db.data()+8, 3);
    put16(db.data()+12, 0x100);
    put16(db.data()+14, 3);
    constexpr const char *names[] = {"cx.lvl","mss.lvl","xo.lvl"};
    for (unsigned i = 0; i < 3; ++i) {
        auto *entry = db.data() + 144 + i * 24;
        std::memcpy(entry, names[i], std::strlen(names[i]));
        put32(entry+16, 0x30000 + 4 * i);
        put16(entry+20, i < 2 ? 10 : 0);
        put16(entry+22, i * 12);
        auto *levels = db.data() + 144 + 0x100 + 12 * i;
        put16(levels + 2, 0x80);
        put16(levels + 4, i ? 0x180 : 0x100);
        put16(levels + 6, 0x200);
    }
    return db;
}

int legacy_cmd_tests() {
    ThorModemCmdDb out{};
    auto db = valid();
    auto run = [&](ThorModemCmdStatus expected) {
        assert(thorModemCmdDbRead(db.data(), db.size(), out) == expected);
    };
    run(kThorCmdOk);
    assert(out.cx.address==0x30000 && out.cx.corner==3);
    assert(out.mss.address==0x30004 && out.mss.corner==2 && out.xo.address==0x30008);
    db[4]=0; run(kThorCmdInvalid);
    db=valid(); db.resize(16); run(kThorCmdInvalid);
    db=valid(); put16(db.data()+14, 0xffff); run(kThorCmdInvalid);
    db=valid(); db[144+48]=0; run(kThorCmdMissing);
    db=valid(); std::memcpy(db.data()+144+48, db.data()+144, 8); run(kThorCmdDuplicate);
    db=valid(); put32(db.data()+144+48+16, 0x30000); run(kThorCmdDuplicate);
    db=valid(); put16(db.data()+12, 0); run(kThorCmdInvalid);
    db=valid(); put16(db.data()+144+0x100+6, 0x140); run(kThorCmdCornerMissing);
    db=valid(); put16(db.data()+144+0x100+4, 0); run(kThorCmdCornerMissing);
    db=valid(); put32(db.data()+144+16, 0x40000); run(kThorCmdInvalid);
    std::puts("PASS 11 CMD DB vectors: stock-layout corners, absent XO, corrupt spans, alias, duplicates, malformed corner and short read");
    return 0;
}
