# v284 首帧崩溃与用户报告的严重发热

2026-12-03。两张手机照片，屏幕时间水印为 13:20。内核 UUID 与 Mac mini 上 v284 的发布记录匹配。Mac 的上一轮监听于 13:35 到期，未收到此会话的 fastboot 或 recovery 连接。初步定位依据照片和匹配的内核文件，持久化记录于 14:52 冷却后取回。

## 崩溃位置

CPU 4 报告 preemption disable timeout exceeded。栈从 presenter、show、drawLayer 进入 beginGraphics、PE_initialize_console、initialize_screen、gc_enable，再进入抢占计时检查。在 v284 的 unstripped 内核中，gc_enable 起点为 0xfffffff009d0c740，偏移 0xac 为 0xfffffff009d0c7ec，其前一条指令在 0xfffffff009d0c7e8 调用 lck_ticket_unlock。锁的临界区是 vc_render_font(0) 拆离旧字形缓冲；释放旧缓冲位于锁外。此处测到的时间可能包含等锁与持锁两部分，照片无法指出当时哪一线程持锁。首帧清屏和 v284 的单线程像素拷贝都在该调用之后。

屏上 Boot 与 Calendar 的秒值分别为 0x1cd 与 0x223，相差约 86 秒。照片拍摄时间与触发 panic 的瞬间需要分别看待。GPU 最近事件与不完整的 stackshot 都属于附加信息。

## 崩溃后的 CPU 和屏幕

v284 的 thor_witness_panic_screen 进入时只记一次 start，每页忙等到 (页号+1) × 15 秒。三页显示一轮后（约 45 秒），所有后续截止时间均已过去，诊断区域会反复重绘，直到设备复位。无面板时原代码也在空循环中等待。这个缺陷可以由源代码确认。现场没有 iOS 运行期温度、电流或功率读数，无法量化它贡献了多少热量，也无法据此判定电池或 SoC 过热触发了 panic。

## v285 处置与复核

- 首个有效图层提交时先尝试取得视频控制台同一把锁。已有的字形写入可以完成。竞争时 presenter 释放面板锁、归还 IOSurface 读取权并休眠，再尝试同一笔已保留的提交。达到 64 次等待后让调用者看到 busy；未提交的帧不会被记作成功。成功后继续走标准控制台释放。
- 保留原始 panic、抢占 watchdog 与原有持久化尝试。诊断页每页单独计时，一轮后回到首页，在 ARM WFE 循环中等待。若 panic 状态没有新的硬件事件，当前页会停留在屏幕上。无法取得面板时同样进入等待。
- 使用已有的显式按负载调频模式。移除帧率或触摸直接请求三个簇全部最高档的策略；高负载仍可申请高频。流畅度与热量需要真机分别验证。
- 主机测试模拟控制台写入并发、临时竞争、取消和正常移交，以及单页、三页、严重延迟的唤醒。真机冷却期间仅在 Mac 构建。

## 冷却后取回的原始记录

14:52 的 recovery 只读快照导出了 37 个文件，校验记录为零写入。PongPanic-v235-1.bin 的 THORPAN1 记录有效长度 14,237 字节（含 64 字节头），其中 XNU 原文 4,891 字节、附加诊断 9,282 字节。内核 UUID 0405D768-BA7C-32FD-80BE-4A83B7D9B479 和启动会话 FEF0D91B-AA40-4D9B-B5EE-BE37D168571C 都与照片一致。CPU 4、kernel_task 的线程 179，记录 122772 个计时器 tick，门限为 120000。持久化调用栈与首帧控制台移交的定位一致。

PongConsole-kernel-v235.txt 没有本版构建标记。本次从 PongConsole-v172.txt 唯一匹配的 v284 构建行开始，保留 966,249 字节的控制台片段。完整快照及解析输出位于 work/v284-bringup/capture-20261203-145248/。电池 29.4 °C、cpu_therm 34.118 °C、GPU 两区 37.4 和 37.1 °C，均为此次进入 recovery 后的读数。
