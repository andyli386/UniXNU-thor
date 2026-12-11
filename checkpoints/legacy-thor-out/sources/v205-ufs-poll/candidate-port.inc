struct HardwareTransferPort {
  uint64_t deadline, shortPollStarted = 0;
  unsigned immediatePolls = 0;
  bool usedDelay = false;
  uint32_t doorbell () { return read32 (gHost.hc, 0x58); }
  uint32_t interrupt () { return read32 (gHost.hc, 0x20); }
  uint32_t completedOcs () {
    cacheInvalidate (gHost.virt, 64);
    return *reinterpret_cast<volatile uint32_t *> (gHost.virt + 8) & 0xff;
  }
  bool expired () { return mach_absolute_time () >= deadline; }
  void delay () {
    // The Thor CPU driver has no powergate latency, so IODelay(2) may block
    // on a kernel timer. Recheck this one doorbell briefly without masking
    // IRQs or preemption. A long command resumes the normal delayed loop.
    if (!usedDelay && gHost.shortPollTicks && immediatePolls < 16 &&
        mach_absolute_time () - shortPollStarted < gHost.shortPollTicks) {
      ++immediatePolls;
      __asm__ volatile("yield" ::: "memory");
      return;
    }
    usedDelay = true;
    IODelay (2);
  }
};
