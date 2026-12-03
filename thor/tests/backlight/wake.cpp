#include "ThorWakeDimming.h"
#include <cassert>
#include <initializer_list>
#include <cstdio>

int main() {
    static_assert(sizeof(kThorPanelDisplayOn) == 4 && sizeof(kThorPanelDisplayOff) == 4);
    for (bool on : {false, true}) {
        const uint8_t *packet = on ? kThorPanelDisplayOn : kThorPanelDisplayOff;
        assert(packet[0] == (on ? 0x29 : 0x28));
        assert(packet[1] == 0 && packet[2] == 0x05 && packet[3] == 0x80);
    }
    assert(thorFadeLevel(4, 856, 0, 185000000) == 4);
    assert(thorFadeLevel(4, 856, 92500000, 185000000) == 430);
    assert(thorFadeLevel(4, 856, 185000000, 185000000) == 856);
    assert(thorFadeLevel(856, 4, 92500000, 185000000) == 430);
    assert(thorFadeLevel(4, 856, 0, 0) == 856);
    for (uint32_t level : {4u, 314u, 2047u}) {
        const ThorWakePacket wake(level);
        assert(sizeof(wake.bytes) == 12 && wake.bytes[0] == 3 && wake.bytes[1] == 0);
        assert(wake.bytes[2] == 0x39 && wake.bytes[3] == 0x40 && wake.bytes[4] == 0x51);
        assert((unsigned(wake.bytes[5]) << 8 | wake.bytes[6]) == level && wake.bytes[7] == 0xff);
        for (unsigned i = 0; i < 4; ++i) assert(wake.bytes[8+i] == kThorPanelDisplayOn[i]);
    }
    ThorWakeDimming dim;
    assert(dim.awake && !dim.awaitingLevel && !dim.due(1000));
    dim.power(false);
    assert(!dim.current(dim.generation));
    dim.power(true);
    const auto firstWake = dim.generation;
    assert(dim.current(firstWake) && dim.awaitingLevel && !dim.due(1000));

    dim.wakeBatch(1120, true);
    assert(!dim.awaitingLevel && !dim.due(1119) && dim.due(1120));
    dim.restored(false, 1170);
    assert(!dim.due(1169) && dim.due(1170));
    dim.restored(true, 1220);
    assert(!dim.due(2000));

    dim.power(false);
    dim.power(true);
    assert(!dim.current(firstWake) && dim.awaitingLevel);
    dim.wakeBatch(2120, false);
    assert(dim.awaitingLevel && dim.due(2120));
    dim.restored(false, 2170);
    dim.restored(false, 2220);
    dim.restored(false, 2270);
    assert(dim.restoreAttempts == 3 && !dim.due(3000));

    dim.wakeBatch(3120, true);
    dim.power(false);
    assert(!dim.due(3120));
    dim.power(true);
    assert(!dim.due(3120) && dim.awaitingLevel && dim.restoreAttempts == 0);
    dim.wakeBatch(4120, true, 4285);
    assert(!dim.due(4184));
    dim.targetSent();
    assert(dim.due(4185));
    dim.wakeBatch(5120, true, 5285);
    dim.targetSent();
    assert(!dim.due(5119) && dim.due(5120));
    dim.wakeBatch(6120, true, 6285);
    assert(!dim.due(6284) && dim.due(6285));
    dim.restored(false, 6335);
    dim.targetSent();
    assert(!dim.due(6334) && dim.due(6335));
    dim.wakeBatch(7120, true, 7285);
    dim.power(false);
    assert(!dim.earliestRestore && !dim.due(9000));
    std::puts("PASS: initial state, wake deadline, retries, sleep cancellation and stale generations");
}
