# 本次卡顿与 120 Hz 缺失分析

证据目录：`recovery-current-capture-20261119T134659Z`。

## 可以直接由日志证明的结论

1. **软件启动路径主动跳过 GPU scanout。**

   `Data/logs/PongConsole.txt` 的启动段写明：

   - `MiniIOMobileFramebuffer: native CPU copy; direct GPU scanout skipped`（原始行 551）
   - 随后仅声明 `software refresh 120 Hz`，并写明 `physical refresh unmeasured`（原始行 553）。

   这说明面板的目标频率是 120 Hz，但该运行段没有使用 GPU 直接写屏；每帧要走 CPU 全屏 copy，不能把面板的 120 Hz 当成实际 120 FPS。

2. **提交端确实掉到个位数甚至 0 FPS。**

   在同一份 `PongConsole.txt` 的最新连续运行段：

   - `2126.929563`: 21.384 s 内 192 帧，约 8 FPS；`writer_waited=189`、GPU wait 6641 us、86 次 late。
   - `2152.104171`: 23.929 s 内 6 帧，约 0.25 FPS；`not_ready=3`、`gave up=3`。
   - 同时触摸帧 gap 达 `18,252,017 us`（约 18.25 s）和 `21,548,802 us`（约 21.55 s）。

   这些数值与用户看到的“严重掉帧”一致，问题在提交/写屏链路，不是面板把刷新率降到 60 Hz。

3. **GPU handoff 在运行中失败并污染了 IOSurface。**

   约 `2108.663775` 出现：

   - `PONG GPU PRODUCER ... status=0xe00002c2`（`kIOReturnNoResources`）
   - 两条 `Pong Metal: handoff failure stage=runtime`
   - surface 113、110、114 被标记 `poison=producer-end`

   之后仍反复看到 poisoned surface 被提交（例如 swap 21014、21016、21020），并在 2126/2152 秒统计中出现 `not_ready`、长 gap 和放弃提交。代码中 `gpuHandoff` 对 `gpuFailed` surface 会返回 `kIOReturnNotReady`；因此这是可自行恢复性较差的路径，至少会使相关 surface 永久拒绝 GPU handoff，直到重新创建/重启。

4. **GPU 初始化本身不是首个失败点。**

   启动段有 `CP ready; authenticated nonsecure fence`、`real IOAcceleratorES provider published`、`NativeAdreno complete runtime publication status=0x0`，运行中还有 `real Vulkan-backed device created status=0x0`。因此不能把本次卡顿简单归为“GPU 没启动”。首要问题是 scanout 被 CPU copy 强制绕过，随后 handoff/提交资源不足又触发 poisoned surface。

## 当前证据仍不能证明的内容

- `recovery-current-capture` 里持久化日志混有多个历史 boot 段；不能仅凭 recovery 目录断言设备刚才实际启动的就是 v193，必须看下一次临时启动时新增的 boot id 与第一条 `native CPU copy`/`GPU scanout worker ready`。
- `0xe00002c2` 的确是 no-resources，但仅凭这条 receipt 还不能确定是 ring 空间、BO/job hold，还是其他 dispatch 资源耗尽；需要同一 boot 的 submit/ring/BO 计数。
- 当前没有 `GPU fault`、SMMU fault 或 kernel panic 的直接证据。

## 下一候选的必要条件

- 不再使用 `fb_copy=1`；否则日志会再次明确跳过 direct GPU scanout，无法验证 120 FPS。
- 用户态 `PongMetalScanout` 的 `0xe00002d8` retry 必须真正进入镜像内正在加载的 bundle/dylib；仅修改 boot args 或 staging 源码不算部署。
- GPU handoff 失败时需要按 surface/connection 做可恢复退避：清理未提交 hold、重新获取新 surface；不要让 `gpuFailed` 的旧 surface 继续进入下一轮提交。
