#include <cassert>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <pthread.h>
#include <thread>

struct tu_bo {
   uint32_t gem_handle;
   int refcnt;
   uint64_t darwin_handle, iova, darwin_alloc_size, size;
   void *map;
   uint32_t darwin_token;
   bool darwin_read_only;
};
struct darwin_retired_bo {
   uint64_t handle, iova, size;
   void *mapping;
   uint32_t token, fence;
   bool cacheable, read_only;
};
using VkResult = int;
constexpr VkResult VK_SUCCESS = 0;
constexpr VkResult VK_ERROR_DEVICE_LOST = -4;
struct darwin_retire_state {
   pthread_mutex_t lock;
   darwin_retired_bo *entries;
   unsigned capacity, head, count;
   VkResult failure;
   uint64_t enqueued;
   uint32_t completed;
   darwin_retired_bo cache;
   unsigned frees;
};
struct tu_device {
   darwin_retire_state *darwin_retire;
   pthread_rwlock_t dma_bo_lock;
   int vk;
};
static struct {
   pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
   uint32_t last_fence = 17;
} dw;

static void u_rwlock_rdlock(pthread_rwlock_t *lock) { assert(pthread_rwlock_rdlock(lock) == 0); }
static void u_rwlock_rdunlock(pthread_rwlock_t *lock) { assert(pthread_rwlock_unlock(lock) == 0); }
static bool p_atomic_dec_zero(int *value) { return __atomic_sub_fetch(value, 1, __ATOMIC_ACQ_REL) == 0; }
static void tu_debug_bos_del(tu_device *, tu_bo *) {}
static void tu_dump_bo_del(tu_device *, tu_bo *) {}
#define TU_RMV(...) ((void)0)
static VkResult vk_device_set_lost(int *, const char *) { return VK_ERROR_DEVICE_LOST; }

static void darwin_reap_locked(tu_device *, darwin_retire_state *retire)
{
   while (retire->count) {
      darwin_retired_bo &pending = retire->entries[retire->head];
      if (pending.fence > retire->completed)
         return;
      if (pending.cacheable)
         retire->cache = pending;
      else
         ++retire->frees;
      pending = {};
      retire->head = (retire->head + 1) % retire->capacity;
      --retire->count;
   }
}

struct Interleaving {
   pthread_mutex_t *retire_lock = nullptr;
   std::mutex lock;
   std::condition_variable changed;
   bool published = false;
   bool consumed = false;
};
static thread_local Interleaving *interleaving;
static bool force_oom;

static int unlock_and_pause(pthread_mutex_t *lock)
{
   int result = pthread_mutex_unlock(lock);
   assert(result == 0);
   if (interleaving && lock == interleaving->retire_lock) {
      std::unique_lock<std::mutex> hold(interleaving->lock);
      interleaving->published = true;
      interleaving->changed.notify_one();
      interleaving->changed.wait(hold, [] { return interleaving->consumed; });
   }
   return result;
}

static void *controlled_calloc(size_t count, size_t size)
{
   return force_oom ? nullptr : std::calloc(count, size);
}

#define pthread_mutex_unlock unlock_and_pause
#define calloc controlled_calloc
#include FINISH_SOURCE
#undef calloc
#undef pthread_mutex_unlock

struct Fixture {
   int backing = 0;
   darwin_retire_state retire{};
   tu_device device{};
   tu_bo bo{42, 1, 42, 0x230000, 4096, 1184, &backing, 7, true};

   Fixture() {
      retire.completed = 17;
      device.darwin_retire = &retire;
      assert(pthread_mutex_init(&retire.lock, nullptr) == 0);
      assert(pthread_rwlock_init(&device.dma_bo_lock, nullptr) == 0);
   }
   ~Fixture() {
      free(retire.entries);
      assert(pthread_mutex_destroy(&retire.lock) == 0);
      assert(pthread_rwlock_destroy(&device.dma_bo_lock) == 0);
   }
};

static void exercise_reuse(bool expect_legacy)
{
   Fixture f;
   Interleaving order;
   order.retire_lock = &f.retire.lock;
   std::thread finishing([&] {
      interleaving = &order;
      darwin_bo_finish(&f.device, &f.bo);
      interleaving = nullptr;
   });

   {
      std::unique_lock<std::mutex> hold(order.lock);
      order.changed.wait(hold, [&] { return order.published; });
      assert(pthread_mutex_lock(&f.retire.lock) == 0);
      auto hit = f.retire.cache;
      f.retire.cache = {};
      assert(pthread_mutex_unlock(&f.retire.lock) == 0);

      assert(hit.handle == 42 && hit.fence == 17 && hit.read_only && hit.size == 4096);
      assert((f.bo.gem_handle == 0) == !expect_legacy);

      // A hit reuses the same native-ID-indexed tu_bo slot.
      f.bo = {42, 1, hit.handle, hit.iova, hit.size, 1184, hit.mapping, hit.token,
              hit.read_only};
      order.consumed = true;
      order.changed.notify_one();
   }
   finishing.join();
   uint64_t wire_handle = f.bo.darwin_handle;
   constexpr uint32_t wire_bytes = 1184;
   assert(wire_handle == (expect_legacy ? 0u : 42u));
   assert(f.retire.enqueued == 1 && f.retire.count == 0);
   std::printf("forced reuse: wire handle=%llu bytes=%u\n",
               static_cast<unsigned long long>(wire_handle), wire_bytes);
}

static void exercise_pending_fence()
{
   Fixture f;
   f.retire.completed = 16;
   darwin_bo_finish(&f.device, &f.bo);
   assert(f.bo.darwin_handle == 0 && f.retire.cache.handle == 0 && f.retire.count == 1);
   assert(f.retire.entries[f.retire.head].fence == 17);
   f.retire.completed = 17;
   darwin_reap_locked(&f.device, &f.retire);
   assert(f.retire.cache.handle == 42 && f.retire.count == 0);
}

static void exercise_retained_reference()
{
   Fixture f;
   f.bo.refcnt = 2;
   darwin_bo_finish(&f.device, &f.bo);
   assert(f.bo.darwin_handle == 42 && f.bo.refcnt == 1 && f.retire.enqueued == 0);
   darwin_bo_finish(&f.device, &f.bo);
   assert(f.retire.cache.handle == 42 && f.retire.enqueued == 1);
}

static void exercise_uncacheable()
{
   Fixture f;
   f.bo.darwin_alloc_size = 0;
   darwin_bo_finish(&f.device, &f.bo);
   assert(f.retire.cache.handle == 0 && f.retire.frees == 1 && f.bo.darwin_handle == 0);
}

static void exercise_oom()
{
   Fixture f;
   force_oom = true;
   darwin_bo_finish(&f.device, &f.bo);
   force_oom = false;
   assert(f.retire.failure == VK_ERROR_DEVICE_LOST);
   assert(f.retire.enqueued == 0 && f.retire.cache.handle == 0 && f.retire.frees == 0);
   assert(f.bo.darwin_handle == 0);
}

int main(int argc, char **argv)
{
   assert(argc == 2);
   exercise_reuse(std::strcmp(argv[1], "legacy") == 0);
   exercise_pending_fence();
   exercise_retained_reference();
   exercise_uncacheable();
   exercise_oom();
   std::printf("%s: five scenarios passed\n", argv[1]);
}
