#include <cassert>
#include <cstdint>
struct MiniIOSurface { std::uint8_t gpuPoisonReports = 0; };
enum GpuPoisonReport : uint8_t {
    kGpuPoisonWriterRetry = 1,
    kGpuPoisonDisplayRetry = 2,
};

static bool
logGpuPoisonReceipt(unsigned &count)
{
    if (count >= 24) {
        return false;
    }
    ++count;
    return true;
}

static bool
logGpuPoisonRetry(MiniIOSurface *surface, GpuPoisonReport flag, unsigned &count)
{
    if (surface->gpuPoisonReports & flag) {
        return false;
    }
    surface->gpuPoisonReports |= flag;
    return logGpuPoisonReceipt(count);
}


int main()
{
    unsigned writer=0, display=0;
    MiniIOSurface first;
    for (unsigned i = 0; i < 100; ++i) {
        assert(logGpuPoisonRetry(&first, kGpuPoisonWriterRetry, writer) == (i == 0));
        assert(logGpuPoisonRetry(&first, kGpuPoisonDisplayRetry, display) == (i == 0));
    }
    assert(writer == 1 && display == 1);
    for (unsigned i = 0; i < 100; ++i) {
        MiniIOSurface fresh;
        assert(logGpuPoisonRetry(&fresh, kGpuPoisonWriterRetry, writer) == (i < 23));
    }
    assert(writer == 24 && display == 1);
    MiniIOSurface newer;
    assert(!logGpuPoisonRetry(&newer, kGpuPoisonWriterRetry, writer));
    assert(logGpuPoisonRetry(&newer, kGpuPoisonDisplayRetry, display));
    assert(writer == 24 && display == 2);
}
