#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "ufs/ModemFirmwareFat.h"
static uint32_t le32(const uint8_t *p) { return ThorModemFat::read32(p); }
#include "ufs/ModemFirmwareMetadata.h"
extern "C" unsigned modemReplay(ThorModemFatRead read, void *context, uint8_t *out, size_t bytes)
{
    ThorModemFatMetadata md{};
    uint8_t scratch[4096];
    if (bytes != sizeof(md.mdt) || !thorModemReadFat(read, context, ThorModemFat::imageSize, md, scratch))
        return 0;
    memcpy(out, md.mdt, sizeof(md.mdt));
    return thorModemMdtLayout(md) ? 2 : 1;
}
