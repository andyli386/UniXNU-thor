# 同一连接上 GPU fence 等待与映射的对照

v209 的 Turnip 通过同一 dw.conn 调用同步 WaitFence 和 IOConnectMapMemory64。XNU 对普通 externalMethod 持连接的 IPC 读锁，直到该次调用返回；map_memory_into_task 持写锁。驱动的轮询期间可以释放内部 g.lock，但这不会释放外层 IPC 锁。未找到 ABI1 对应的用户态异步 fence 通知。轮询一次可以读取完成状态，随后要等待进度仍需同步调用。空队列上运行时可以在自己的条件变量等待。

实验直接提取这两次检查的 XNU 锁包装，以及生产 dw_call、dw_status_to_vk、dw_wait_fence_raw、dw_wait_fence_locked_free、darwin_sync_wait、darwin_bo_map 和 vk_darwin_sync_wait_many，引用 22H374 的 NativeAdrenoABI.h。在 macOS arm64 上用原生 pthread 读写锁和可控的完成条件代替内核门锁和 GPU 中断。一个线程等待实际由测试方稍后发出的完成事件，另一个具有 user-interactive QoS 的线程映射独立 BO。每个分片大小重复 10 次，交替有限和无限逻辑截止时间。分片常量是三个版本唯一的生产函数差异。这里测量的 CPU 时间属于主机上的等待线程。

| 单次等待上限 | 竞争下的映射耗时中位 | 在完成事件之前映射成功 | 单个 pending fence 约 150ms 且无人映射时的等待调用中位 | 等待线程 CPU 中位 |
|---:|---:|---:|---:|---:|
| 100 ms | 43.73 ms | 0 / 10 | 2 | 63 µs |
| 2 ms | 2.96 ms | 10 / 10 | 53 | 1,320 µs |
| 1 ms | 1.47 ms | 10 / 10 | 103 | 3,331 µs |

三版对零超时、已过期的截止时间、未提交和已触发的 sync、异步触发真完成、内核调用被中止、device lost 返回及资源回收的测试均通过。发出完成事件之前没有任何版本提前返回成功。只有真实 fence 成功后才退役覆盖的 inflight 项并执行 deferred BO 回收。未提交的 sync 在零等待和有限等待中都没有发 WaitFence。对未完成且没有 map 的长 fence，短分片会持续唤醒。这个回归使固定缩短超时不适合交付。原 Turnip 源码还保留一项历史现场记录：使用 1ms 切片时，166 秒内发 258,682 次等待，97% 超时。未对手机进行能耗测试。

依据 v209 校验过的当前会话控制台，38 个保存的成功慢等待读取来自 backboardd，单次请求超时均至少 90ms，实耗为 16.04 至 22.27 ms，中位 17.79 ms。这些是经过筛选的慢记录。它们能说明与正在申请的 mmap 相遇时可能跨过 8.33 ms 帧预算，无法决定是否导致了用户所见的最后一次定格。

此外，已有 vk_darwin_sync_wait_many 的 WAIT_ANY 分支在轮询中只判成功，会重试一个已经返回设备失败的 fence。在可控的内核失败回归里，它把约 4ms 的截止时间等完后返回 VK_TIMEOUT。v209 最后一份真实栈到的是 Completion::poll 的单条 timeline 等待，其 SemaphoreWaitInfo 使用缺省 flags。这个独立错误不能代替对该次冻结的归因。

results.json、fingerprints.json、build_probe.py、fixture.cc、scenarios.cc 与 final-{100,2,1}.txt 记录了输入和结果。未生成生产补丁或镜像。
