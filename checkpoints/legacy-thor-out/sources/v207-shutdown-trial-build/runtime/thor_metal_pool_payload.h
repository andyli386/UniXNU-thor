#pragma once
#define THOR_METAL_POOL_PAYLOAD_BYTES 22824720u
#define THOR_METAL_POOL_NAME "thor-metal-pool-v204-2a12a3b7d83479ea"
#define THOR_TURNIP_V162_PAYLOAD_BYTES 18072848u
extern const unsigned char thor_metal_pool_payload[THOR_METAL_POOL_PAYLOAD_BYTES];
extern const unsigned char thor_turnip_v162_payload[THOR_TURNIP_V162_PAYLOAD_BYTES];
__asm__(".section __TEXT,__const\n.p2align 12\n.globl _thor_metal_pool_payload\n_thor_metal_pool_payload:\n.incbin \"/__THOR_ARCHIVE__/THOR_OUT/v207-shutdown-trial-build/runtime/PongMetalBridge.dylib\"\n.text\n");
__asm__(".section __TEXT,__const\n.p2align 12\n.globl _thor_turnip_v162_payload\n_thor_turnip_v162_payload:\n.incbin \"/__THOR_ARCHIVE__/THOR_OUT/v207-shutdown-trial-build/runtime/libvulkan_freedreno.dylib\"\n.text\n");
