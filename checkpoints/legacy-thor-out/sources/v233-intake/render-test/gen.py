"""Build a host test of the witness panel text from the kernel header (prepare/run.sh compiles it).

The panel functions are copied unchanged from thor_witness_v233.h, together with XNU's own font,
and driven with a sample report; the result is page.png (1440x3200, as the panel would show it).
"""
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
header = root.parent.parent / "v233-unified/build-tree/.cache/xnu-work/osfmk/kern/thor_witness_v233.h"
font = root.parent.parent / "v233-unified/build-tree/.cache/xnu-work/osfmk/console/iso_font.c"
src = header.read_text()
panel = src[src.index("/* ======================= panel text"):src.index("/* ======================= report text")]
defs = src[src.index("#define THOR_WITNESS_MIN"):src.index("/* ---- inputs: plain stores")]
consts = "\n".join(l for l in defs.splitlines() if l.startswith("#define") and ("THOR_WITNESS_MIN" in l or "_SCALE" in l))
glyphs = font.read_text()
glyphs = glyphs[glyphs.index("unsigned char iso_font"):]

harness = r'''
// Host check of the witness panel text: the functions are copied unchanged from thor_witness_v233.h.
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
struct vc_info { unsigned v_height, v_width, v_depth, v_rowbytes; unsigned long v_baseaddr; char rest[200]; };
struct vc_info vinfo;
static uint32_t pixels[3200 * 1472];
#define __printflike(a, b)
static unsigned strlen_(const char *s) { return (unsigned)strlen(s); }
#define strlen strlen_
'''

footer = r'''
int main(int argc, char **argv)
{
	static char report[65536];
	size_t length = 0;
	unsigned width, body, pages, page, i;
	vinfo.v_width = 1440; vinfo.v_height = 3200; vinfo.v_depth = 32; vinfo.v_rowbytes = 5888; vinfo.v_baseaddr = (unsigned long)pixels;
	/* a grey "UI" behind the banner */
	for (i = 0; i < 3200 * 1472; i++) pixels[i] = 0xff404040;
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		"THOR WITNESS V233: TOUCHES WITHOUT FRAMES at T=160.912 s");
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		" last console read by pid 6: 4.213 s ago");
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		" last frame to the panel: 6.020 s ago; last touch: 2.931 s ago");
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		" kernel text fffffff007004000..fffffff00b700000, panic_spin_forever at fffffff009ab1234 (slide reference)");
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		" threads: 1483 scanned, 3 runnable, 1460 waiting (120 uninterruptible)");
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		"pid=41 backboardd threads=38 run=0 wait=38 unint=0");
	length += (size_t)snprintf(report + length, sizeof report - length, "%s\n",
		" t511 WU pri=47/47 u=1041a2b3c,1b2c3d4e5 we=ffffffe12a3b4c58 k=fffffff00912abf0,fffffff0080c1234");
	for (i = 0; i < 150; i++) {
		length += (size_t)snprintf(report + length, sizeof report - length,
			"pid=%u sample%u threads=%u run=%u wait=%u unint=%u\n", 300 + i, i, 1 + i % 7, i % 2, 6, 0);
	}
	page = argc > 1 ? (unsigned)atoi(argv[1]) : 0;
	width = 1440 / THOR_WITNESS_CW - 2;
	body = 3200 / THOR_WITNESS_CH - 4;
	pages = (thor_witness_rows(report, length, width) + body - 1) / body;
	printf("cells %ux%u, width %u, body %u, pages %u, showing page %u\n", 1440 / THOR_WITNESS_CW, 3200 / THOR_WITNESS_CH, width, body, pages, page);
	thor_witness_page("HANG 1: TOUCHES WITHOUT FRAMES  (full text in /private/var/logs/PongConsole-kernel-v233.txt)",
	    report, length, page * body, body, page, pages);
	if (argc > 2) {
		thor_witness_page("KERNEL PANIC", "CPU%u has failed to respond to cross-call after %llu nanoseconds (timeout = %llu ns)", 98, 0, 2, 0, 1);
	}
	FILE *f = fopen("page.ppm", "wb");
	fprintf(f, "P6\n1440 3200\n255\n");
	for (unsigned y = 0; y < 3200; y++) {
		for (unsigned x = 0; x < 1440; x++) {
			uint32_t p = pixels[y * 1472 + x];
			fputc((p >> 16) & 255, f); fputc((p >> 8) & 255, f); fputc(p & 255, f);
		}
	}
	fclose(f);
	return 0;
}
'''
out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("render-test.c")
out.write_text(harness + consts + "\n" + glyphs + "\n" + panel + footer)
print("wrote", out, len(harness + consts + glyphs + panel + footer), "bytes")
