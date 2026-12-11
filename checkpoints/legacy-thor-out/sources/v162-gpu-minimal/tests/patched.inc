static void
darwin_bo_finish(struct tu_device *dev, struct tu_bo *bo)
{
   assert(bo->gem_handle);

   u_rwlock_rdlock(&dev->dma_bo_lock);

   if (!p_atomic_dec_zero(&bo->refcnt)) {
      u_rwlock_rdunlock(&dev->dma_bo_lock);
      return;
   }

   tu_debug_bos_del(dev, bo);
   tu_dump_bo_del(dev, bo);

   if (bo->map && bo->darwin_token)
      TU_RMV(bo_unmap, dev, bo);
   TU_RMV(bo_destroy, dev, bo);

   struct darwin_retire_state *retire = (struct darwin_retire_state *)dev->darwin_retire;
   pthread_mutex_lock(&retire->lock);
   darwin_reap_locked(dev, retire);
   if (retire->count == retire->capacity && retire->failure == VK_SUCCESS) {
      /* The ring grows, its records in order from the head. */
      const unsigned capacity = retire->capacity ? retire->capacity * 2 : 64;
      struct darwin_retired_bo *entries = (struct darwin_retired_bo *)calloc(capacity, sizeof(*entries));
      if (entries) {
         for (unsigned i = 0; i < retire->count; ++i)
            entries[i] = retire->entries[(retire->head + i) % retire->capacity];
         free(retire->entries);
         retire->entries = entries;
         retire->capacity = capacity;
         retire->head = 0;
      }
   }
   if (retire->count < retire->capacity) {
      pthread_mutex_lock(&dw.lock);
      uint32_t fence = dw.last_fence;
      pthread_mutex_unlock(&dw.lock);
      unsigned slot = (retire->head + retire->count) % retire->capacity;
      retire->entries[slot] = {bo->darwin_handle, bo->iova, bo->darwin_alloc_size ? bo->darwin_alloc_size : bo->size, bo->map,
                               bo->darwin_token, fence, bo->darwin_alloc_size != 0, bo->darwin_read_only};
      ++retire->count;
      ++retire->enqueued;
   } else if (retire->failure == VK_SUCCESS) {
      /* No reusable range is reported on error. The kernel still owns the handle
       * and view; connection teardown must drain them, even if this record cannot fit. */
      retire->failure = vk_device_set_lost(&dev->vk, "deferred BO queue cannot grow; retaining native allocation");
   }

   /* Cache hits look up the same sparse record by native handle. Clear it
    * before the reap can publish that handle for reuse under this lock. */
   memset(bo, 0, sizeof(*bo));
   darwin_reap_locked(dev, retire);
   pthread_mutex_unlock(&retire->lock);

   u_rwlock_rdunlock(&dev->dma_bo_lock);
}
