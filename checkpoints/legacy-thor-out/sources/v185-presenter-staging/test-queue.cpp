#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <thread>
struct HarnessCall { std::atomic<bool> scheduled{false}; };
using thread_call_t = HarnessCall *;
using thread_call_param_t = void *;
static void thread_call_enter(thread_call_t call) { call->scheduled.store(true); }
static uint64_t micros(uint64_t value) { return value; }
static unsigned last, observed, missing;
static void IOLog(const char *format, ...)
{
    va_list args;
    va_start(args,format);
    if (strstr(format,"dropped=")) {
        missing += va_arg(args,unsigned);
    } else {
        unsigned seq=va_arg(args,unsigned);
        uint64_t touch=va_arg(args,uint64_t);
        uint64_t enqueue=va_arg(args,uint64_t);
        assert(seq>last && touch==seq && enqueue==uint64_t(seq)*2);
        ++observed;last=seq;
    }
    va_end(args);
}
#include "frame-queue.inc"
static void push(ThorFrameReceiptQueue &q,unsigned n)
{
    ThorFrameReceipt r{};
    r.swap=n;r.touch=n;r.enqueued=uint64_t(n)*2;
    q.push(r);
}
static void drain(ThorFrameReceiptQueue &q)
{
    while(q.call->scheduled.exchange(false)) ThorFrameReceiptQueue::drain(&q,nullptr);
}
int main()
{
    HarnessCall c;
    ThorFrameReceiptQueue q{};q.call=&c;
    q.head=q.tail=UINT32_MAX-5;
    for(unsigned i=1;i<=80;i++) push(q,i);
    ThorFrameReceiptQueue::drain(&q,nullptr);
    assert(observed==16 && missing==16);
    drain(q);assert(observed==64 && q.head==q.tail && last==64);
    for(unsigned i=81;i<=144;i++) push(q,i);
    drain(q);assert(observed==128 && missing==16 && last==144);
    std::atomic<bool> finished{false};
    std::thread producer([&] {
        for(unsigned i=145;i<=200144;i++) {
            push(q,i);
            if(i%123==0) std::this_thread::yield();
        }
        finished.store(true);
    });
    while(!finished.load()) {
        drain(q);
        std::this_thread::yield();
    }
    producer.join();drain(q);
    assert(observed+missing==200144 && q.head==q.tail);
    puts("PASS bounded loss accounting, 16-record dispatch, rollover, ordered copy and concurrent drain");
}
