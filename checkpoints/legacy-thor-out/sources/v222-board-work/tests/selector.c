#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
enum { CNSS_BDF_ELF, CNSS_BDF_BIN, CNSS_BDF_REGDB, CNSS_BDF_HDS };
enum { HARDWARE_PROJECT_L1, HARDWARE_PROJECT_L1A, HARDWARE_PROJECT_L2, HARDWARE_PROJECT_L2S,
       HARDWARE_PROJECT_L3, HARDWARE_PROJECT_L3S, HARDWARE_PROJECT_L10 };
enum { CountryGlobal=1, MAX_FIRMWARE_NAME_LEN=64 };
struct cnss_plat_data { struct { u32 chip_id; } chip_info; struct { u32 board_id; } board_info;
                       struct { u32 bdf_type; } ctrl_params; };
static int model;
static int get_hw_version_platform(void) { return model; }
static int get_hw_country_version(void) { return CountryGlobal; }
#define cnss_pr_err(...) ((void)0)
static void cnss_bus_add_fw_prefix_name(struct cnss_plat_data *p,char *out,const char *name) {
    (void)p; assert(strlen(name)<MAX_FIRMWARE_NAME_LEN); strcpy(out,name);
}
#include "stock-selector.inc"
struct ath11k_base { struct { struct {u32 chip_id,board_id;} target; } qmi; };
struct ath11k_board_data { char selected[64]; };
static unsigned calls;
static int result;
static int ath11k_core_fetch_board_data_api_1(struct ath11k_base *ab, struct ath11k_board_data *bd, const char *name) {
    (void)ab;assert(strlen(name)<sizeof(bd->selected));strcpy(bd->selected,name);++calls;return result;
}
#include "production-selector.inc"
int main(void) {
    struct cnss_plat_data stock={0};struct ath11k_base ab={0};struct ath11k_board_data bd={0};
    char expected[MAX_FIRMWARE_NAME_LEN];
    for(model=HARDWARE_PROJECT_L1;model<=HARDWARE_PROJECT_L1A;model++) {
        for(unsigned gf=0;gf<2;gf++) {
            stock.chip_info.chip_id=ab.qmi.target.chip_id=gf?0x51:0x41;
            for(unsigned id=0;id<=65536;id++) {
                stock.board_info.board_id=ab.qmi.target.board_id=id==65536?0xffffffff:id;
                assert(!cnss_get_bdf_file_name(&stock,CNSS_BDF_ELF,expected,sizeof(expected)));
                result=(id & 1)?-ENOENT:0;
                assert(ath11k_core_fetch_bdf(&ab,&bd)==result);
                assert(!strcmp(expected,bd.selected));
            }
        }
    }
    result=-ENOENT;
    assert(!cnss_get_bdf_file_name(&stock,CNSS_BDF_REGDB,expected,sizeof(expected)));
    assert(ath11k_core_fetch_regdb(&ab,&bd)==result && !strcmp(expected,bd.selected));
    assert(!strcmp(expected,"regdb_xiaomi.bin") && calls==4*65537+1);
    puts("262,148 real Thor L1/L1A ELF selector inputs match the compiled stock CNSS function; REGDB and missing-file propagation matched with one request.");
}
