// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once

namespace ThorPasProbe {
// Successful local characterization of the six resource paths is distinct
// from registering an ICC writer. Only this one-shot diagnostic can use
// Cape's absent-provider path and it requests no BCM transactions.
struct Admission {
    bool requested, methods, newOutbound, routes, railsHeld, noProvider;
    bool allowed() const { return requested && methods && newOutbound && routes && railsHeld && noProvider; }
};

enum class End { AuthUnknown, ShutdownUnknown, OffUnknown, StopBitUnconfirmed, Stopped };
template<class Ops> End run(Ops &ops)
{
    // Missing ACK or FATAL cannot invalidate ownership established by a
    // successful AUTH. Always issue one owned SHUTDOWN on that path.
    if (!ops.authenticate()) return End::AuthUnknown;
    ops.observeReady();
    bool stopSent = ops.requestStop();
    bool cleared = true;
    if (stopSent) { ops.waitStopAck(); cleared = ops.clearStop(); }
    bool shut = ops.shutdown();
    if (!shut) return End::ShutdownUnknown;
    if (!ops.loadOff()) return End::OffUnknown;
    return cleared ? End::Stopped : End::StopBitUnconfirmed;
}
}
