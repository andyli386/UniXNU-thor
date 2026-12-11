   mtx_lock(&dev->vis_stream_mtx);

   if (!dev->vis_stream_bo || max_size > dev->vis_stream_size ||
       min_vis_stream_count > dev->vis_stream_count) {
      const uint32_t size = MAX2(dev->vis_stream_size, max_size);
      const uint32_t count = MAX2(dev->vis_stream_count, min_vis_stream_count);
      result = tu_bo_init_new(dev, &dev->vk.base, &bo, (uint64_t) size * count,
                              TU_BO_ALLOC_INTERNAL_RESOURCE, "visibility stream");
      if (result != VK_SUCCESS) {
         mtx_unlock(&dev->vis_stream_mtx);
         return result;
      }

      if (dev->vis_stream_bo)
         tu_bo_finish(dev, dev->vis_stream_bo);
      dev->vis_stream_bo = bo;
      dev->vis_stream_size = size;
      dev->vis_stream_count = count;
   }

   bo = dev->vis_stream_bo;
   vis_stream_count = dev->vis_stream_count;

   mtx_unlock(&dev->vis_stream_mtx);

