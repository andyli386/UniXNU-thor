from pathlib import Path
import difflib
p=Path(__file__).resolve().parent
s=(p/'base/MiniIOSurface.cpp').read_text()
a=s.index('defaultBytesPerElement(uint32_t format)')
b=s.index('\n/*',a)
h=s[a:b]
h=h.replace('case 0x00000008:', 'case 0x00000008:\n\tcase 0x00000028: /* 8-bit indexed gray */')
h=h.replace("case FOURCC('L', '5', '6', '5'):", """case 0x00000010: /* 16BE555 */
	case FOURCC('5', '5', '5', '1'):
	case FOURCC('b', '1', '6', 'g'):
	case FOURCC('2', 'C', '0', '8'):
	case FOURCC('L', '0', '1', '0'):
	case FOURCC('L', '0', '1', '2'):
	case FOURCC('L', '5', '6', '5'):""")
h=h.replace("case FOURCC('R', 'G', 'h', 'A'):", """case 0x00000018: /* 24-bit RGB */
	case FOURCC('2', '4', 'B', 'G'):
		return 3;
	case FOURCC('b', '4', '8', 'r'):
		return 6;
	case FOURCC('2', 'C', '0', 'f'):
	case FOURCC('b', '6', '4', 'a'):
	case FOURCC('l', '6', '4', 'r'):
	case FOURCC('R', 'G', 'h', 'A'):""")
result=s[:a]+h+s[b:];(p/'candidate/MiniIOSurface.cpp').write_text(result)
name='iokit/Kernel/MiniIOSurface.cpp'
(p/'v221-iosurface-packed-geometry.patch').write_text(''.join(difflib.unified_diff(s.splitlines(True),result.splitlines(True),'a/'+name,'b/'+name)))
