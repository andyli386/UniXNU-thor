#pragma once
#include <cstdio>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <array>
using wait_result_t=int;
using thread_t=void*;
using kern_return_t=int;
constexpr auto THREAD_NULL=nullptr;
constexpr auto THREAD_CONTINUE_NULL=nullptr;
constexpr unsigned kIOMapAnywhere=1,kIOMapInhibitCache=2,KERN_SUCCESS=0;
static uint32_t regs[4][1024];
struct IOMemoryMap {uint32_t *regs; uintptr_t getVirtualAddress(){return reinterpret_cast<uintptr_t>(regs);} void release(){}};
struct IODeviceMemory {
 unsigned n;
 static IODeviceMemory *withRange(uintptr_t address,unsigned size) {
  if(size!=4096) std::abort();
  const unsigned i=address==0x17d09000?3:(address-0x17d91000)/4096;
  if(i>=4)std::abort();
  static IODeviceMemory memory[4]={{0},{1},{2},{3}};return memory+i;
 }
 IOMemoryMap *map(unsigned) {static IOMemoryMap maps[4]={{regs[0]},{regs[1]},{regs[2]},{regs[3]}};return maps+n;}
 void release(){}
};
static void *current_thread(){return nullptr;}
static void thread_terminate(void*){std::abort();}
static void thread_block(void*){std::abort();}
static void thread_deallocate(void*){}
extern int requested;
static bool PE_parse_boot_argn(const char* name,void *out,size_t n){
 if(strcmp(name,"pong_cpu_policy")||n!=4)std::abort();
 if(requested==-1)return false;
 *static_cast<unsigned*>(out)=static_cast<unsigned>(requested);return true;
}
static int kernel_thread_start(void(*worker)(void*,int),void*,thread_t*){worker(nullptr,0);return 0;}
#define IOLog(...) std::printf(__VA_ARGS__)
static uint64_t tick=10000, idle[8]={},sample=0;
static uint64_t mach_absolute_time(){return tick;}
static void IOSleep(unsigned ms);
