import hashlib,subprocess
from pathlib import Path
w=Path(__file__).resolve().parents[1];src=w/'deps/cnss'
qmi=(src/'qmi.c').read_text(); main=(src/'main.c').read_text()
mod=(w.parent/'v221-intake/recovery-cnss2.ko').read_bytes()
def logical_lines(s):return ' '.join(s.split())
q=logical_lines(qmi)
assert 'CNSS_BDF_TYPE_DEFAULT CNSS_BDF_ELF' in logical_lines(main)
assert 'case CNSS_BDF_REGDB: snprintf(filename_tmp, filename_len, REGDB_FILE_NAME_XIAOMI);' in q
assert '#define CHIP_ID_GF_MASK 0x10' in q
assert 'get_hw_version_platform()' in q and 'case CNSS_BDF_ELF:' in q
for n in ['regdb_xiaomi.bin','bd_l1.elf','bd_l1gf.elf','bdwlan.e%02x','bdwlang.e%02x','bdwlan%02x.e%02x']:
    assert n.encode()+b'\0' in mod,n
assert 'else plat_priv->board_info.board_id = 0xFF;' in q
print('Stock cnss2 module', hashlib.sha256(mod).hexdigest())
print('Default ELF + successful QMI TARGET_CAP: board TLV if available; missing -> 0xff.')
print('For L1/L1A and board=0xff, chip bit 0x10 selects bd_l1gf.elf (set) or bd_l1.elf (clear).')
print('For board<0xff: bdwlang.eXX (set) or bdwlan.eXX (clear). For board>0xff: bdwlanHH.eLL (both).')
print('CNSS REGDB directly requests regdb_xiaomi.bin. There is no generic-filename retry in that download path.')
print('Guest has not received a valid WLAN QMI TARGET_CAP. No calibration variant or device MAC selected.')
