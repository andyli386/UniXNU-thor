from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
old=(p/'packed-receipt/MiniIOSurface.cpp').read_text()
helper="""/* CoreVideo can describe the channels in each Y/CbCr plane explicitly.
 * Plain IOSurfaceCreate callers with no component arrays report zero.
 * Preserve only complete arrays representable in the existing result ABI. */
static void
readYCbCrComponents(OSDictionary *props, uint32_t format, minisurf_plane *plane)
{
	if (props == NULL) return;
	switch (format) {
	case FOURCC('4','2','0','v'): case FOURCC('4','2','0','f'):
	case FOURCC('x','4','2','0'): case FOURCC('x','f','2','0'):
		break;
	default:
		return;
	}
	struct Field { const char *key; uint8_t *values; };
	const Field fields[] = {
		{ "IOSurfacePlaneComponentNames", plane->componentName },
		{ "IOSurfacePlaneComponentTypes", plane->componentType },
		{ "IOSurfacePlaneComponentRanges", plane->componentRange },
		{ "IOSurfacePlaneComponentBitDepths", plane->componentBitDepth },
		{ "IOSurfacePlaneComponentBitOffsets", plane->componentBitOffset },
	};
	uint8_t values[5][4] = {};
	uint32_t count = 0;
	for (unsigned f = 0; f < sizeof(fields) / sizeof(fields[0]); ++f) {
		OSObject *property = props->getObject(fields[f].key);
		if (property == NULL) continue;
		OSArray *array = OSDynamicCast(OSArray, property);
		if (!array) return;
		const unsigned length = array->getCount();
		if (!length || length > 4 || (count && count != length)) return;
		count = length;
		for (unsigned i = 0; i < length; ++i) {
			OSNumber *value = OSDynamicCast(OSNumber, array->getObject(i));
			if (!value || value->unsigned64BitValue() > UINT8_MAX) return;
			values[f][i] = (uint8_t)value->unsigned64BitValue();
		}
	}
	if (!count) return;
	for (unsigned f = 0; f < sizeof(fields) / sizeof(fields[0]); ++f) {
		memcpy(fields[f].values, values[f], count);
	}
	plane->componentCount = (uint8_t)count;
}

"""
needle='static void\ndescribeComponents(';s=old.replace(needle,helper+needle);assert old.count(needle)==1
loc='\t\t\tif ((uint64_t) p->offset + p->size > needed) {'
assert s.count(loc)==1;s=s.replace(loc,'\t\t\treadYCbCrComponents(pd, format, p);\n'+loc)
name='iokit/Kernel/MiniIOSurface.cpp'
def delta(a,b):return ''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),'a/'+name,'b/'+name))
(p/'candidate/MiniIOSurface.cpp').write_text(s)
(p/'v221-iosurface-plane-components-addon.patch').write_text(delta(old,s))
