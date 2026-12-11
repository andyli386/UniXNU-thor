from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
old=(p/'geometry-only/MiniIOSurface.cpp').read_text()
s=(p/'base/MiniIOSurface.cpp').read_text()
a=s.index('/* Bytes per element when the client did not say. */')
b=s.index('/*\n * Two-plane',a)
g=s[a:b]
table="""/* Packed CoreVideo formats whose element size differs from the fallback. */
struct MiniPackedFormat {
	uint32_t format;
	uint32_t bytes;
};
static constexpr MiniPackedFormat gPackedFormats[] = {
	{ 0x00000028, 1 }, /* 8-bit indexed gray */
	{ 0x00000010, 2 }, /* 16BE555 */
	{ FOURCC('5','5','5','1'), 2 }, { FOURCC('b','1','6','g'), 2 },
	{ FOURCC('2','C','0','8'), 2 }, { FOURCC('L','0','1','0'), 2 }, { FOURCC('L','0','1','2'), 2 },
	{ 0x00000018, 3 }, /* 24-bit RGB */
	{ FOURCC('2','4','B','G'), 3 }, { FOURCC('b','4','8','r'), 6 },
	{ FOURCC('2','C','0','f'), 8 }, { FOURCC('b','6','4','a'), 8 }, { FOURCC('l','6','4','r'), 8 },
};
static constexpr unsigned kPackedFormatCount = sizeof(gPackedFormats) / sizeof(gPackedFormats[0]);
static uint8_t gPackedReports[kPackedFormatCount]; /* protected by gSurfaceLock */

/* Called only on successful creation under gSurfaceLock. */
static bool
reservePackedReport(unsigned slot)
{
	if (slot >= kPackedFormatCount || gPackedReports[slot] >= 2) return false;
	++gPackedReports[slot];
	return true;
}

"""
g=g.replace('defaultBytesPerElement(uint32_t format)','defaultBytesPerElement(uint32_t format, unsigned *inferredSlot = NULL)')
g=g.replace('default:\n\t\treturn 4;','''case FOURCC('B', 'G', 'R', 'A'):
	case FOURCC('R', 'G', 'B', 'A'):
		return 4;
	default:
		for (unsigned i = 0; i < kPackedFormatCount; ++i) {
			if (gPackedFormats[i].format == format) {
				if (inferredSlot != NULL) *inferredSlot = i;
				return gPackedFormats[i].bytes;
			}
		}
		return 4;''')
s=s[:a]+table+g+s[b:]
s=s.replace('uint32_t hsub, vsub;','uint32_t hsub, vsub;\n\tunsigned inferredSlot = kPackedFormatCount;')
s=s.replace(' : defaultBytesPerElement(format);',' : defaultBytesPerElement(format, &inferredSlot);')
assert s.count('&inferredSlot')==1
needle='sh->sysMemOnly = (uint8_t) dictNumber(props, "IOSurfaceSysMemOnly", 0);\n\tIOLockUnlock(gSurfaceLock);'
repl='''sh->sysMemOnly = (uint8_t) dictNumber(props, "IOSurfaceSysMemOnly", 0);
	const bool reportInferred = reservePackedReport(inferredSlot);
	IOLockUnlock(gSurfaceLock);
	if (reportInferred) {
		char process[32] = {};
		proc_selfname(process, sizeof(process));
		IOLog("THOR IOSURFACE PACKED V221: pid=%d process=%s sid=%u format=%#x width=%u height=%u planes=%u bpe=%u row=%u row_inferred=%u offset=%u alloc=%u\\n",
		    proc_selfpid(), process, sid, format, width, height, planeCount, bpe, bpr,
		    dictNumber(props, "IOSurfaceBytesPerRow", 0) == 0 ? 1u : 0u, offset, alloc);
	}'''
assert s.count(needle)==1;s=s.replace(needle,repl)
name='iokit/Kernel/MiniIOSurface.cpp'
def delta(a,b):return ''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+name,'b/'+name))
(p/'candidate/MiniIOSurface.cpp').write_text(s)
(p/'v221-iosurface-packed-receipt-addon.patch').write_text(delta(old,s))
(p/'v221-iosurface-packed-total.patch').write_text(delta((p/'base/MiniIOSurface.cpp').read_text(),s))
