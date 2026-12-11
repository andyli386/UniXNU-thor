# v195 staged patch：提交前资源失败不永久 poison IOSurface

## 触发证据

最新持久化日志在同一个运行段先出现：

- `PONG GPU PRODUCER ... submit ... status=0xe00002c2`（kIOReturnNoResources）
- 紧接着 `Pong Metal: handoff failure stage=runtime st=5`
- 相关 IOSurface 被 `poison=producer-end`
- 后续同一 surface 继续出现 `poison=1`，并造成 `not_ready`、长时间 touch frame gap

## 修复思路

`NativeBridgeMetalFrontend.mm` 已有 `_schedulingDelivered`。只有收到 `didSchedule`，才证明命令缓冲区已经被运行时接受并可能开始 DMA。若提交在此之前返回资源不足，则 `pongsurface::complete(..., failed=false)` 仅释放持有，不把 surface 永久标记为 `gpuFailed`。

已调度后仍按原逻辑 poison，保留 DMA 生命周期安全性。

本目录只有 staged patch，尚未编译、尚未进入任何镜像，也没有对设备执行操作。

## 当前状态（2026-11-19）

- `v195-pre-submit-abort` 已生成并通过 FAT 回读与 SHA-256 校验；镜像只包含 `0001` 的提交前不 poison 修复，未包含 `0002`/`0003`。
- `0002-wait-for-scanout-worker-final.patch` 已用 `git apply --check` 在 PongAdreno 子仓库验证，仍是 staged patch。
- `0003-pong-metal-transient-handshake-retry.patch` 修正 Busy 常量并为 worker 的 Busy/NotReady 增加 32 ms 有界重试；已用 `git apply --check` 在 PongMetal 子仓库验证，仍是 staged patch。
- 当前设备无 fastboot/adb，未执行临时启动或刷写。

补丁选择：`0002-wait-for-scanout-worker-bounded.patch` 是较窄的版本，只等待已知 worker handoff；`0002-wait-for-scanout-worker-final.patch` 会在 worker 尚未 ready 时也等待 12 ms，可能放大 CPU fallback 的延迟。优先使用 bounded 版本。
