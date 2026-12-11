"""Host test of THOR WITNESS V234's symbolication: the kernel's own functions, run on the booted image.
usage: gen.py <thor_witness_v234.h> <booted kernel.macho>
Then: symbol-test <kernel.macho> [address ...]
"""
from pathlib import Path
import subprocess, sys

header = Path(sys.argv[1]).read_text()
kernel = Path(sys.argv[2]).resolve()
out = Path(__file__).resolve().parent
a = header.index("/* ======================= symbols ======================= */")
b = header.index("/* ======================= panic extras ======================= */")
code = header[a:b]
pairs = [
    ("delta = linkedit->vmaddr - linkedit->fileoff;",
     "delta = (uint64_t)(const void *)header;   /* host: file offsets count from the header */"),
    ("uint64_t address = (uint64_t)(const void *)header;", "uint64_t address = THOR_TEXT_BASE;"),
]
for old, new in pairs:
    if code.count(old) != 1:
        raise SystemExit(f"expected one match for {old!r}, found {code.count(old)}")
    code = code.replace(old, new)
harness = r'''
#include <mach-o/loader.h>
#include <mach-o/nlist.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define _mh_execute_header host_image.header
static struct { struct mach_header_64 header; unsigned char rest[(1u << 27) - 32]; } host_image;
static uint64_t THOR_TEXT_BASE;
static uint64_t vm_kernel_stext, vm_kernel_etext;
typedef uintptr_t vm_offset_t;
#define kvtophys(p) ((uint64_t)(uintptr_t)(p))
#define kalloc_data(size, flags) calloc(1, size)
#define Z_WAITOK 1
#define Z_ZERO 2
#define THOR_WITNESS_SYMBOLS_MAX 131072u
#define THOR_WITNESS_FUNCTIONS_MAX 65536u
struct thor_witness_symbol { uint64_t address; const char *name; };
static struct thor_witness_symbol *thor_witness_symbols;
static unsigned thor_witness_symbol_count;
static uint64_t thor_witness_function_start[THOR_WITNESS_FUNCTIONS_MAX];
static unsigned thor_witness_function_count;
static void thor_witness_symbols_load(void);
static void thor_witness_describe(uint64_t address, char *out, size_t capacity);
'''
tail = r'''
static void thor_witness_symbols_load(void);
int main(int argc, char **argv)
{
	FILE *f = fopen(argv[1], "rb");
	size_t n = fread(&host_image, 1, sizeof host_image, f);
	(void)n;
	{
		const struct mach_header_64 *h = &host_image.header;
		const struct load_command *c = (const struct load_command *)(h + 1);
		for (uint32_t i = 0; i < h->ncmds; i++, c = (const struct load_command *)((const char *)c + c->cmdsize)) {
			if (c->cmd == LC_SEGMENT_64 && !strncmp(((const struct segment_command_64 *)c)->segname, "__TEXT", 16)) {
				THOR_TEXT_BASE = ((const struct segment_command_64 *)c)->vmaddr;
			} else if (c->cmd == LC_SEGMENT_64 && !strncmp(((const struct segment_command_64 *)c)->segname, "__TEXT_EXEC", 16)) {
				vm_kernel_stext = ((const struct segment_command_64 *)c)->vmaddr;
				vm_kernel_etext = vm_kernel_stext + ((const struct segment_command_64 *)c)->vmsize;
			}
		}
	}
	thor_witness_symbols_load();
	printf("%u functions, %u symbols indexed\n", thor_witness_function_count, thor_witness_symbol_count);
	for (int i = 2; i < argc; i++) {
		char text[160];
		uint64_t address = strtoull(argv[i], NULL, 16);
		thor_witness_describe(address, text, sizeof text);
		printf("  %#llx -> %s\n", (unsigned long long)address, text);
	}
	return 0;
}
'''
(out / "symbol-test.c").write_text(harness + code + tail)
r = subprocess.run(["xcrun", "clang", "-O1", "-Wall", "-Wno-unused-function", "-o", str(out / "symbol-test"), str(out / "symbol-test.c")], capture_output=True, text=True)
print(r.stderr[-600:])
