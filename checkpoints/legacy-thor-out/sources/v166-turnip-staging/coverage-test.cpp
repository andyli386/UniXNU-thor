#include "bridge/HostCacheCoverage.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <initializer_list>
#include <utility>
#include <vector>

using Range = std::pair<uint64_t, uint64_t>;
using Ranges = std::vector<Range>;

static Ranges gaps(uintptr_t base, size_t bytes, Ranges covered)
{
    std::sort(covered.begin(), covered.end());
    Ranges uncovered;
    forEachUnconfirmedHostRange(base, bytes, covered,
                                [&](uintptr_t start, size_t count) {
        uncovered.emplace_back(start, count);
    });
    return uncovered;
}

int main()
{
    constexpr auto page = 4096u;
    const uintptr_t base = 0x200000;
    assert(gaps(base, 3 * page, {}) == Ranges({{base, 3 * page}}));
    assert(gaps(base, 3 * page, {{base, 3 * page}}).empty());
    assert(gaps(base, 3 * page, {{base-page, 3*page}}) == Ranges({{base+2*page, page}}));
    assert(gaps(base + 17, 3 * page, {{base+page, 2*page}}) ==
           Ranges({{base+17, page-17}, {base+3*page, 17}}));
    assert(gaps(base, 3 * page, {{base, page}, {base+2*page, page}}) == Ranges({{base+page, page}}));
    assert(gaps(base, 3 * page, {{base, 2*page}, {base+page, 2*page}, {base, page}}).empty());
    assert(gaps(base, 3 * page, {{base+4*page, page}, {base-page, page}}) == Ranges({{base, 3 * page}}));
    assert(gaps(base, 3 * page, {{base+32, 2*page}, {base, 7}}) == Ranges({{base, 3 * page}}));
    assert(gaps(UINTPTR_MAX-page, page*2, {}).empty());
    assert(gaps(UINTPTR_MAX-2*page+1, page, {{UINTPTR_MAX-page+1, 2*page}}).size() == 1);
    const size_t actual_surface_bytes = 18'841'600;
    const size_t covered_bytes = 18'432'000;
    assert(gaps(base, actual_surface_bytes, {{base-page, covered_bytes}}) ==
           Ranges({{base+covered_bytes-page, actual_surface_bytes-covered_bytes+page}}));

    // Each mask samples different overlap and extent combinations. Compare
    // the production helper's half-open ranges to an independent byte oracle.
    const Ranges candidates = {{base-2*page, 3*page}, {base, 2*page}, {base+page, 3*page},
                               {base+2*page, page}, {base+3*page, 3*page}, {base+6*page, page}};
    for (unsigned mask = 0; mask < (1u << candidates.size()); ++mask) {
        Ranges covered;
        for (size_t i = 0; i < candidates.size(); ++i)
            if (mask & (1u << i))
                covered.push_back(candidates[i]);
        for (const auto offset : {0u, 17u, page, 2u * page + 39u}) {
            const uintptr_t start = base + offset;
            const size_t length = 3 * page - 2;
            const auto uncovered = gaps(start, length, covered);
            uintptr_t previous = start;
            for (const auto &gap : uncovered) {
                assert(gap.first >= previous);
                assert(gap.second && gap.first + gap.second <= start + length);
                previous = gap.first + gap.second;
            }
            for (uintptr_t p = start; p < start + length; ++p) {
                const auto contains = [p](const auto &range) {
                    return p >= range.first && p - range.first < range.second;
                };
                assert(std::any_of(uncovered.begin(), uncovered.end(), contains) !=
                       std::any_of(covered.begin(), covered.end(), contains));
            }
        }
    }
    std::puts("Confirmed-coverage subtraction PASS (256 byte-oracle cases)");
}
