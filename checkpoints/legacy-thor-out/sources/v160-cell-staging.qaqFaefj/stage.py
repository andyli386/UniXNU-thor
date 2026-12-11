from difflib import unified_diff
from pathlib import Path
import sys


def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected exactly one anchor: {before!r}")
    return text.replace(before, after, 1)


def edit(source, destination, relative, transform):
    before = (source / relative).read_text()
    after = transform(before)
    assert before != after
    output = destination / relative
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(after)
    return ''.join(unified_diff(
        before.splitlines(keepends=True), after.splitlines(keepends=True),
        fromfile=f'a/{relative}', tofile=f'b/{relative}',
    ))


def arm_init(text):
    text = replace_once(
        text, 'bool thor_modem_smem_admitted;\n#endif',
        'bool thor_modem_smem_admitted;\n' + (here / 'modem-dma.c.in').read_text() + '#endif',
    )
    match = '                                    cell[5] == 0x200000 && cell[22] == 1 && cell[23] == 435;'
    return replace_once(
        text, match, match + '\n'
        '                                if (thor_modem_smem_admitted) {\n'
        '                                    thor_modem_dma_preflight(chosen, cell);\n'
        '                                }',
    )


def smem(text):
    text = replace_once(
        text,
        '''/* Snapshot the remote-owned allocation bounds and item header exactly once.
 * The MSS probe intentionally uses the uncached private item layout. */
static int find_mss_inbound(const QcomSmem *smem, const QcomSmemPartition *part,
    uint32_t *offset, uint32_t *length)
{
    const uint32_t end = rd(smem, part->offset + 12);
    const uint32_t cached = rd(smem, part->offset + 16);
    if (end < PART_HEADER || end > cached || cached > part->size) {
        return QcomSmemCorrupt;
    }''',
        '''/* Walk only the snapshotted bounds, never a live free mark. */
static int find_mss_uncached(const QcomSmem *smem, const QcomSmemPartition *part,
    uint32_t end, uint32_t *offset, uint32_t *length)
{''',
    )
    anchor = 'static void smem_snapshot_barrier(void)'
    text = replace_once(text, anchor, (here / 'smem-cached.c.in').read_text() + anchor)
    return replace_once(
        text,
        '''    uint32_t data, bytes;
    status = find_mss_inbound(smem, &part, &data, &bytes);
    if (status) {''',
        '''    const uint32_t uncached = rd(smem, part.offset + 12);
    const uint32_t cached = rd(smem, part.offset + 16);
    if (uncached < PART_HEADER || uncached > cached || cached > part.size) {
        return QcomSmemCorrupt;
    }
    smem_snapshot_barrier();
    uint32_t data, bytes;
    status = find_mss_uncached(smem, &part, uncached, &data, &bytes);
    if (status == QcomSmemMissing) {
        status = find_mss_cached(smem, &part, cached, &data, &bytes);
    }
    smem_snapshot_barrier();
    if (rd(smem, part.offset + 12) != uncached || rd(smem, part.offset + 16) != cached) {
        return QcomSmemUnstable;
    }
    if (status) {''',
    )


here = Path(__file__).resolve().parent
base = Path(sys.argv[1])
xnu = base / 'build-tree/.cache/xnu-work'
power = base / 'device/drivers/PongPower'
here.joinpath('thor-v160-mss-xnu.patch').write_text(edit(
    xnu, here / 'xnu', 'osfmk/arm/arm_init.c', arm_init,
))
here.joinpath('thor-v160-mss-power.patch').write_text(
    edit(power, here / 'power', 'QcomSmem.c', smem)
    + edit(
        power, here / 'power', 'PongPlatformResources.cpp',
        lambda text: replace_once(text, 'state = "uncached-item-missing"', 'state = "item-missing"'),
    )
)
