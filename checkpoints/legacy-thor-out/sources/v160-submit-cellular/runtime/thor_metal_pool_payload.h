#pragma once
#define THOR_METAL_POOL_PAYLOAD_BYTES 22811744u
#define THOR_METAL_POOL_NAME "thor-metal-pool-7ab7b5a9"
extern const unsigned char thor_metal_pool_payload[22811744];
__asm__(".section __TEXT,__const\n.p2align 12\n.globl _thor_metal_pool_payload\n_thor_metal_pool_payload:\n.incbin \"/__THOR_ARCHIVE__/THOR_OUT/v160-submit-cellular/runtime/PongMetalBridge.dylib\"\n.text\n");
