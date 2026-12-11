from pathlib import Path
d=Path(__file__).parent/'b/device/drivers/NativeUfs'
p=d/'ModemFirmwareAccess.h'
s=p.read_text().replace('  unsigned slot;','  bool admitted;\n  unsigned slot;',1)
a=s.index('static int modemFirmwareAdmit(')
b=s.index('  bzero(probe, sizeof(*probe));',a)
s=s[:a]+'''// Firmware readers share the validated, read-only GPT admission. The last
// reader releases it. Access remains restricted to the two known partitions.
static unsigned gThorFirmwareReaders;
static int modemFirmwareAdmit(ModemFirmwareProbe &probe)
{
  IOLockLock(gHost.lock);
  int status = ENXIO;
  if (gHost.ready && !gHost.poisoned)
    status = gThorFirmwareReaders ? 0 : modemFirmwareGptVerifyLocked(probe);
  probe.admitted = status == 0;
  if (probe.admitted) {
    ++gThorFirmwareReaders;
  } else if (!gThorFirmwareReaders) {
    gHost.modemFirmwareGptVerified = false;
    gHost.modemFirmwareBlocks = 0;
  }
  IOLockUnlock(gHost.lock);
  return status;
}

static void modemFirmwareFinish(ModemFirmwareProbe *probe)
{
  IOLockLock(gHost.lock);
  if (probe->admitted && --gThorFirmwareReaders == 0) {
    gHost.modemFirmwareGptVerified = false;
    gHost.modemFirmwareBlocks = 0;
  }
  IOLockUnlock(gHost.lock);
'''+s[b:]
key='// Called once on the full-verification worker'
s=s.replace(key,'#include "ThorAdspFirmwareAccess.inc"\n\n'+key,1)
key='      thorWifiFirmwareVerify(*probe);'
s=s.replace(key,key+'''
      const int adsp = thorAdspRead(*probe, nullptr, nullptr, nullptr);
      IOLog("THOR ADSP FW V226: slot=%c phase=directory-metadata rc=%d\\n",
            'a' + probe->slot, adsp);''')
p.write_text(s)
p=d/'PongUfsTransport.cpp'
p.write_text(p.read_text()+'''
#if defined(THOR_MODEM_PREFLIGHT_SLOT) && (THOR_MODEM_PREFLIGHT_SLOT == 0 || THOR_MODEM_PREFLIGHT_SLOT == 1)
extern "C" int pong_thor_adsp_read_metadata(void *destination, uint32_t capacity)
{
  if (!destination || capacity < ThorAdspFirmware::mdtBytes) return EINVAL;
  return thorAdspFirmwareAccess(destination,nullptr,nullptr);
}
extern "C" int pong_thor_adsp_load_firmware(uint64_t base, uint64_t size, ThorModemWrite write, void *context)
{
  if (base!=ThorAdspFirmware::base || size!=ThorAdspFirmware::size || !write) return EINVAL;
  return thorAdspFirmwareAccess(nullptr,write,context);
}
#endif
''')
