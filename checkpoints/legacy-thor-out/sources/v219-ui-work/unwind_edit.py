from pathlib import Path
f=Path('candidate/swipe_stack.h')
s=f.read_text()
assert s.count('static bool thor_stack_sample(')==1
start='''/* A frame pointer is sixteen-byte aligned. Limit each look-ahead to its
 * 4 KiB subpage, and re-read an individual record if the wider read fails.
 * Each sampled thread owns this short-lived window. */
struct thor_unwind_window {
    uintptr_t start;
    size_t bytes;
    uint64_t words[32];
};
static bool thor_unwind_pair(struct thor_unwind_window *window, uintptr_t address,
                             uint64_t pair[2])
{
    if (address < window->start || address - window->start >= window->bytes) {
        const size_t subpage_left = 4096 - (address & 4095);
        const size_t bytes = subpage_left < sizeof(window->words) ? subpage_left : sizeof(window->words);
        window->bytes = 0;
        if (!thor_stack_read((vm_address_t)address, window->words, bytes)) {
            return thor_stack_read((vm_address_t)address, pair, 2 * sizeof(*pair));
        }
        window->start = address;
        window->bytes = bytes;
    }
    memcpy(pair, (const unsigned char *)window->words + (address - window->start), 2 * sizeof(*pair));
    return true;
}
'''
s=s.replace('static bool thor_stack_sample(int fd) {',start+'static bool thor_stack_sample(int fd) {')
s=s.replace('            size_t used = 0;', '            size_t used = 0;\n            struct thor_unwind_window window = {.bytes=0};')
s=s.replace('if (!thor_stack_read((vm_address_t)fp, pair, sizeof(pair))) break;', 'if (!thor_unwind_pair(&window, fp, pair)) break;')
assert s.count('thor_unwind_pair(')==2
f.write_text(s)
Path('pair-under-test.h').write_text(start)
