#include <cassert>
#include <cstdint>
#include <cstdio>
#include <initializer_list>
#include "device/drivers/NativeUfs/TransferPoll.h"
constexpr uint64_t never = UINT64_MAX;
constexpr uint64_t shortTicks = 8000ULL * 19200000 / 1000000000;
struct Sim {
  uint64_t now = 0, dbClears = never, ocsChanges = never, fatalAt = never;
  uint64_t perRead = 4, delayTicks = 39, interruptPause = 0, firstDelayTick = never;
  unsigned delayCalls = 0, doorbells = 0, injectOnDoorbell = 0;
  uint32_t ocs = 0;
} sim;
struct Host {
  uintptr_t hc = 0;
  alignas(64) uint32_t words[16] {};
  uint8_t *virt = reinterpret_cast<uint8_t *>(words);
  uint64_t shortPollTicks = shortTicks;
} gHost;
uint32_t read32(uintptr_t, unsigned reg) {
  if (reg == 0x58 && ++sim.doorbells == sim.injectOnDoorbell) sim.now += sim.interruptPause;
  sim.now += sim.perRead;
  if (reg == 0x58) return sim.now < sim.dbClears;
  assert(reg == 0x20);
  return sim.now >= sim.fatalAt ? kUfsFatalStatus : 0;
}
void cacheInvalidate(uint8_t *p, unsigned bytes) {
  assert(p == gHost.virt && bytes == 64);  gHost.words[2] = sim.now >= sim.ocsChanges ? sim.ocs : 15;
}
uint64_t mach_absolute_time() { return sim.now; }
void IODelay(unsigned us) {
  assert(us == 2);
  if (!sim.delayCalls) sim.firstDelayTick = sim.now;
  ++sim.delayCalls;
  sim.now += sim.delayTicks;
}
namespace ctrl {
#include "control-port.inc"
}
namespace next {
#include "candidate-port.inc"
}
struct Outcome {
  UfsTransferEnd end;
  UfsTransferPoll state;
  unsigned delays, peeks;
  uint64_t firstDelay;
};
template<typename Port> Outcome run(Sim setup, uint64_t deadline, bool armed) {
  gHost.shortPollTicks = armed ? shortTicks : 0;
  sim = setup;
  Port p {};
  p.deadline = deadline;
  if constexpr (__is_same(Port, next::HardwareTransferPort)) p.shortPollStarted = sim.now;  UfsTransferPoll state;
  auto end = pollUfsTransfer(p, state);
  unsigned peeks = 0;
  if constexpr (__is_same(Port, next::HardwareTransferPort)) peeks = p.immediatePolls;
  return {end, state, sim.delayCalls, peeks, sim.firstDelayTick};
}
int main() {
  using New = next::HardwareTransferPort;
  using Old = ctrl::HardwareTransferPort;
  const uint64_t timeoutTicks = 1920000;
  for (unsigned us : {0u,1u,2u,4u,8u,9u,20u,100u,1000u}) {
    Sim s;
    s.dbClears = s.ocsChanges = (us * 192 + 9) / 10;
    auto old = run<Old>(s,timeoutTicks,false);
    auto n = run<New>(s,timeoutTicks,true);
    auto other = run<New>(s,timeoutTicks,false);
    assert(old.end == UfsTransferEnd::Completed && n.end == old.end && n.state.ocs == 0);
    assert(other.end == old.end && other.state.polls == old.state.polls && other.delays == old.delays);
    assert(n.peeks <= 16);
    printf("model_ready_us=%u control_delay_calls=%u candidate_peeks=%u candidate_delay_calls=%u\n",us,old.delays,n.peeks,n.delays);
  }
  Sim s; s.perRead = 0;
  auto cap = run<New>(s,400,true);
  assert(cap.end == UfsTransferEnd::Timeout && cap.delays > 0 && cap.peeks == 16 && cap.firstDelay == 0);
  s.perRead = 30;
  auto timer = run<New>(s,400,true);
  assert(timer.end == UfsTransferEnd::Timeout && timer.peeks == 2 && timer.firstDelay == 180);  s = Sim{}; s.injectOnDoorbell = 2; s.interruptPause = 96000;
  auto interrupted = run<New>(s,200000,true);
  assert(interrupted.end == UfsTransferEnd::Timeout && interrupted.peeks == 1 && interrupted.delays > 0);
  auto expired = run<New>(s,400,true);
  assert(expired.end == UfsTransferEnd::Timeout && expired.peeks == 1 && !expired.delays);
  s = Sim{}; s.dbClears = 0; s.ocsChanges = 300;
  auto stale = run<New>(s,2000,true);
  assert(stale.end == UfsTransferEnd::Completed && stale.delays > 0 && !stale.state.doorbellSeen);
  s.ocsChanges = 0; s.ocs = 3;
  auto error = run<New>(s,2000,true);
  assert(error.end == UfsTransferEnd::Completed && error.state.ocs == 3 && error.state.polls == 1);
  s.fatalAt = 0;
  auto fatal = run<New>(s,2000,true);
  assert(fatal.end == UfsTransferEnd::Fatal && fatal.state.ocs == 15 && !fatal.delays);
  s = Sim{}; s.perRead = 0; s.delayTicks = 0;
  auto frozen = run<New>(s,400,true);
  assert(frozen.end == UfsTransferEnd::Timeout && frozen.state.polls == 1000000 && frozen.peeks == 16);
  assert(frozen.delays == 1000000-1-16);
  puts("PASS preemption, time cap, step cap, timeouts, fatal, delayed OCS, OCS error, non-Thor routing");
}