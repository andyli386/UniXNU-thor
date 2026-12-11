namespace PongLowDma {
constexpr unsigned AudioOffset=0,AudioBytes=0x10000,UsbBytes=0x8000;
constexpr unsigned ModemMetadataBytes = 0x10000, RmtfsBytes = 0x280000;

static inline bool modemMetadataAddress(uint64_t &result) {
    return thor_modem_dma_lease && thor_modem_dma_lease(0, ModemMetadataBytes, &result);
}

static inline bool rmtfsAddress(uint64_t &result) {
    return thor_modem_dma_lease && thor_modem_dma_lease(1, RmtfsBytes, &result);
}}
