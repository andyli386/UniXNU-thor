#include "ThorModemAossChannel.h"
#include <cassert>
#include <cstdio>
#include <cstring>

enum class Mode { Typical, Early, Deadline, None, PeerReset, UnstableStart, LateUnadopted, WrongAck, RollbackReset };

struct Proxy {
    ThorAossSnapshot r{};
    Mode mode;
    unsigned reads{}, writes{}, kicks{}, waits{};
    uint32_t offsets[4]{};
    uint32_t values[4]{};

    explicit Proxy(Mode m = Mode::Typical) : mode(m)
    {
        r.words[0] = 0x4d41494c;
        r.words[1] = 1;
        for (unsigned i=3; i<7; ++i) r.words[i] = kThorAossUp;
        r.words[9] = r.words[10] = kThorAossUp;
        r.words[11] = 0;
        r.words[12] = 0xffff0000;
        r.words[13] = 0x2d8;
        r.words[14] = 0x128;
    }

    ThorAossChannelResult open()
    {
        return thorAossOpenChannel([&](ThorAossSnapshot &out) {
            ++reads;
            out = r;
            return !(mode == Mode::UnstableStart && reads == 1) &&
                !(mode == Mode::LateUnadopted && reads > 1 && waits < 3);
        }, [&](unsigned offset, uint32_t value) {
            assert(writes < 4);
            offsets[writes] = offset;
            values[writes++] = value;
            r.words[offset] = value;
        }, [&] {
            ++kicks;
            if ((mode == Mode::Typical && kicks == 2) || (mode == Mode::Early && kicks == 1))
                r.words[12] = kThorAossUp;
            if (mode == Mode::PeerReset && kicks == 1)
                r.words[3] = 0;
            if (mode == Mode::WrongAck && kicks == 1)
                r.words[12] = 0x12345678;
            if (mode == Mode::RollbackReset && kicks == 3)
                r.words[12] = kThorAossUp;
        }, [&] {
            ++waits;
            if ((mode == Mode::Deadline || mode == Mode::LateUnadopted) && waits == 3)
                r.words[12] = kThorAossUp;
            return waits < 3;
        });
    }

    ThorAossChannelResult expect(const char *state, unsigned n)
    {
        const auto result = open();
        assert(std::strcmp(result.state, state) == 0);
        assert(result.freshAck == (!std::strcmp(state, "open-acked") || !std::strcmp(state, "open-acked-at-deadline")));
        assert(writes == n && kicks == n);
        if (n > 0) assert(offsets[0] == 11 && values[0] == kThorAossUp);
        if (n > 1) assert(offsets[1] == 6 && values[1] == kThorAossUp);
        if (n > 2) assert(offsets[2] == 11 && values[2] != kThorAossUp);
        return result;
    }
};

int main()
{
    Proxy typical;
    auto opened = typical.expect("open-acked",2);
    assert(opened.apAck == kThorAossUp && opened.apChannel == kThorAossUp);
    Proxy early(Mode::Early);
    early.expect("open-acked",2);
    Proxy existing;
    existing.r.words[11] = existing.r.words[12] = kThorAossUp;
    existing.expect("existing-open",0);
    Proxy badBox;
    badBox.r.words[14] = 0x130;
    badBox.expect("descriptor-not-admitted",0);
    Proxy badVersion;
    badVersion.r.words[1] = 2;
    badVersion.expect("descriptor-not-admitted",0);
    Proxy badState;
    badState.r.words[12] = 42;
    badState.expect("state-not-admitted",0);
    Proxy peerNotUp;
    peerNotUp.r.words[6] = 0;
    peerNotUp.expect("descriptor-not-admitted",0);
    Proxy fail(Mode::None);
    fail.r.words[11] = 0xffff0000;
    auto rolledBack = fail.expect("timeout-rolled-back",3);
    assert(rolledBack.apChannel == 0xffff0000 && rolledBack.apAck == 0xffff0000);
    Proxy deadline(Mode::Deadline);
    deadline.expect("open-acked-at-deadline",2);
    Proxy peerReset(Mode::PeerReset);
    peerReset.expect("peer-state-changed",1);
    Proxy wrongAck(Mode::WrongAck);
    wrongAck.expect("peer-state-changed",1);
    Proxy unstable(Mode::UnstableStart);
    unstable.expect("unstable",0);
    Proxy unadopted(Mode::LateUnadopted);
    unadopted.expect("peer-ack-unadopted",1);
    Proxy rollbackReset(Mode::RollbackReset);
    rollbackReset.expect("rollback-unverified",3);
    std::puts("PASS 14 AOSS owner vectors: normal/early/deadline fresh ACK, existing-open, bounds/version/state admission, timeout rollback, reset, unstable/late status");
}
