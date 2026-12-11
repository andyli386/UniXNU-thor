static void expect(const char *name, IOMemoryDescriptor *m,uint64_t offset,uint32_t width,uint32_t height,uint32_t pitch,const char *wanted,uint64_t linear) {
    uint64_t actual=UINT64_MAX;
    const char *state=thorScanoutBacking(m,offset,width,height,pitch,actual);
    if(strcmp(state,wanted) || actual !=linear) { std::fprintf(stderr,"%s got %s %llu\n",name,state,(unsigned long long)actual);std::abort(); }
    std::printf("PASS %s\n",name);
}
int main() {
    constexpr uint64_t bytes=3199ULL*5888+5760;
    IOMemoryDescriptor native{4096+bytes,{{0x90000000,4096+bytes}}};
    expect("padded 5888 descriptor after state page", &native,4096,1440,3200,5888,"linear-32bit",bytes);
    expect("out-of-bounds tail", &native,4097,1440,3200,5888,"out-of-bounds",0);
    expect("non BGRA sized row", &native,0,1440,3200,5759,"invalid-layout",0);
    expect("zero height", &native,0,1440,0,5888,"invalid-layout",0);
    expect("missing wrapped descriptor", nullptr,0,1440,3200,5888,"invalid-layout",0);
    IOMemoryDescriptor fragmented{8192,{{0x10000,4096},{0x80000,4096}}};
    expect("endpoint adjacent test detects fragmentation",&fragmented,0,1024,2,4096,"fragmented",4096);
    IOMemoryDescriptor adjacent{8192,{{0x10000,4096},{0x11000,4096}}};
    expect("descriptor divides contiguous physical memory",&adjacent,0,1024,2,4096,"linear-32bit",8192);
    IOMemoryDescriptor edge{8192,{{0xfffff000,8192}}};
    expect("last byte exactly at 32-bit ceiling", &edge,0,1024,1,4096,"linear-32bit",4096);
    expect("32-bit address wrap", &edge,0,1024,2,4096,"outside-32bit",0);
    IOMemoryDescriptor high{8192,{{0x100000000ULL,8192}}};
    expect("high physical range", &high,0,1024,1,4096,"outside-32bit",0);
    IOMemoryDescriptor zero{8192,{{0,8192}}};
    expect("missing physical segment", &zero,0,1024,1,4096,"unresolved",0);
    IOMemoryDescriptor many{9*4096,{}};
    for(unsigned i=0;i<9;i++) many.runs.push_back({0x10000+i*4096,4096});
    expect("bounded scan of adjacent segments", &many,0,1024,9,4096,"segment-limit",8*4096);
}
