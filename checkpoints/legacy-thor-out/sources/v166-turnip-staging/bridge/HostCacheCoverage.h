#pragma once

#include <cstddef>
#include <cstdint>

// The caller supplies kernel-confirmed ranges sorted by address. Keep the
// coverage local to this cache phase and use it only at the same CPU VA.
template<class Ranges, class Flush>
void forEachUnconfirmedHostRange(uintptr_t base, size_t bytes,
                                 const Ranges &confirmed, Flush flush)
{
    constexpr uint64_t abi_page_mask = 4095;
    if (!base || !bytes || bytes > UINTPTR_MAX - base)
        return;

    const uintptr_t end = base + bytes;
    uintptr_t cursor = base;
    for (const auto &range : confirmed) {
        if (range.first >= end)
            break;
        if (!range.first || !range.second ||
            ((range.first | range.second) & abi_page_mask) ||
            range.second > UINTPTR_MAX - range.first)
            continue;

        const uintptr_t covered_end = range.first + range.second;
        if (covered_end <= cursor)
            continue;
        if (range.first > cursor)
            flush(cursor, range.first - cursor);
        if (covered_end >= end)
            return;
        cursor = covered_end;
    }
    flush(cursor, end - cursor);
}
