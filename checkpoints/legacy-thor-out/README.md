# Thor 历史实验索引

这里保留早期显示、输入、功耗、启动、蜂窝及诊断工具的试验版本。目录名称沿用原始实验工作目录。它们不参与当前构建。优先从主线的 thor/versions、驱动仓库和正式检查点还原版本。

本目录共收录 2209 份材料，按内容去重。旧脚本仅供研究，部分依赖私有输入，可能包含历史设备操作。请勿批量执行。私有路径用 /__THOR_ARCHIVE__/ 下的标记替代，设备标识用 THOR_SERIAL_NOT_SET 表示。源文件保持非可执行。SHA256SUMS 对应本目录的公开文件。

## 调试时从哪里开始

- v187 的定格记录提示需要先核对同一次启动、实际运行库和符号。异次启动或不完整的崩溃报告不能单独证明原因。
- v225 至 v227 的实测区分扫描频率、动画时钟、提交完成和真实画面变化。v226 的 105 段连续窗口平均约 121 Hz，同期每秒完成 40.34 次呈现。最后一个窗口中，等待写入方释放平均耗时 10.479 ms。数据只描述当时的版本。
- v233 至 v235 的定格调查以正式记录为准。参阅 [v236 检查点](../../docs/thor-v236-source-checkpoint.md) 和 [v247 检查点](../../docs/thor-v247-source-checkpoint.md)。
- v247 首次启动的照片在约 44 秒显示同步异常。图像及恢复快照保留在设备所有者的旧目录中。v248 与 v249 的诊断改动见对应检查点。

## v247 到 v249 的安装与采集脚本

这些版本的 intake 目录直接下属的 shell 脚本已加入提前退出保护。它们依赖旧分区布局，仅用于查阅。相同内容只保留一份。v248 和 v249 的 read-gpt.sh 均可参考 v247-intake/read-gpt.sh。v209 的渲染阴影索引补丁保存在 v209-metal-display/prepare/ 下。

## 实验目录

| 目录 | 文件数 | 主要内容 |
| --- | ---: | --- |
| [recovery-current-capture-20261119T134659Z](sources/recovery-current-capture-20261119T134659Z/) | 1 | .md × 1 |
| [recovery-fastswipe-20261118.OwVa3Uzm](sources/recovery-fastswipe-20261118.OwVa3Uzm/) | 1 | .md × 1 |
| [session-tools](sources/session-tools/) | 4 | .py × 3, .sh × 1 |
| [v151-balanced-rows](sources/v151-balanced-rows/) | 8 | .sh × 3, .py × 3, .md × 1, .patch × 1 |
| [v152-amp-clusters](sources/v152-amp-clusters/) | 5 | .sh × 2, .py × 2, .patch × 1 |
| [v153-frame-latency](sources/v153-frame-latency/) | 6 | .sh × 2, .patch × 2, .py × 2 |
| [v154-launch-trace](sources/v154-launch-trace/) | 4 | .sh × 2, .py × 2 |
| [v155-input-latency](sources/v155-input-latency/) | 5 | .sh × 3, .py × 2 |
| [v156-switcher-cellular](sources/v156-switcher-cellular/) | 6 | .sh × 3, .py × 3 |
| [v157-switcher-timeline](sources/v157-switcher-timeline/) | 5 | .sh × 4, .py × 1 |
| [v158-frame-cellular](sources/v158-frame-cellular/) | 10 | .py × 6, .sh × 3, .h × 1 |
| [v158-metal-staging](sources/v158-metal-staging/) | 1 | .h × 1 |
| [v159-cell-staging.YZs7BWBP](sources/v159-cell-staging.YZs7BWBP/) | 1 | .py × 1 |
| [v159-cell-staging.kmRBhGCW](sources/v159-cell-staging.kmRBhGCW/) | 5 | .c × 2, .py × 1, .cpp × 1, .h × 1 |
| [v159-fence-modem](sources/v159-fence-modem/) | 8 | .py × 4, .sh × 2, .h × 1, .defconfig × 1 |
| [v159-metal-staging](sources/v159-metal-staging/) | 5 | .sh × 2, .py × 2, .patch × 1 |
| [v159-turnip-staging](sources/v159-turnip-staging/) | 1 | .patch × 1 |
| [v160-cell-staging.qaqFaefj](sources/v160-cell-staging.qaqFaefj/) | 6 | .c × 3, .py × 2, .cpp × 1 |
| [v160-dma-staging](sources/v160-dma-staging/) | 5 | .c × 2, .py × 2, .patch × 1 |
| [v160-gpu-submit-reject](sources/v160-gpu-submit-reject/) | 4 | .py × 2, .cpp × 1, .h × 1 |
| [v160-iosurface-staging](sources/v160-iosurface-staging/) | 4 | .py × 2, .cpp × 1, .h × 1 |
| [v160-submit-cellular](sources/v160-submit-cellular/) | 7 | .py × 4, .sh × 2, .h × 1 |
| [v161-dma-early-staging](sources/v161-dma-early-staging/) | 2 | .py × 1, .c × 1 |
| [v161-motion-rfs](sources/v161-motion-rfs/) | 5 | .py × 2, .sh × 2, .h × 1 |
| [v161-rmtfs-staging](sources/v161-rmtfs-staging/) | 3 | .cpp × 2, .patch × 1 |
| [v161-thor-flip-experiment](sources/v161-thor-flip-experiment/) | 2 | .py × 1, .patch × 1 |
| [v161-thor-phase](sources/v161-thor-phase/) | 1 | .py × 1 |
| [v161-ufs-nv-staging](sources/v161-ufs-nv-staging/) | 3 | .cpp × 2, .h × 1 |
| [v162-cell-staging](sources/v162-cell-staging/) | 5 | .inc × 3, .cpp × 1, .py × 1 |
| [v162-gpu-minimal](sources/v162-gpu-minimal/) | 5 | .py × 2, .inc × 2, .cc × 1 |
| [v162-gpu-staging](sources/v162-gpu-staging/) | 2 | .py × 1, .patch × 1 |
| [v162-switcher-rfs](sources/v162-switcher-rfs/) | 9 | .py × 5, .sh × 3, .h × 1 |
| [v162-turnip-deploy](sources/v162-turnip-deploy/) | 5 | .c × 3, .h × 2 |
| [v163-dpu-staging](sources/v163-dpu-staging/) | 1 | .py × 1 |
| [v163-fence-pas](sources/v163-fence-pas/) | 8 | .py × 4, .sh × 3, .h × 1 |
| [v163-firmware-staging](sources/v163-firmware-staging/) | 13 | .h × 7, .cpp × 4, .sh × 1, .py × 1 |
| [v163-gpu-staging](sources/v163-gpu-staging/) | 7 | .cpp × 3, .py × 2, .h × 2 |
| [v163-pas-staging](sources/v163-pas-staging/) | 7 | .cpp × 3, .py × 2, .h × 1, .inc × 1 |
| [v164-dpu-staging](sources/v164-dpu-staging/) | 1 | .py × 1 |
| [v164-frame-modem](sources/v164-frame-modem/) | 8 | .py × 4, .sh × 3, .h × 1 |
| [v164-gpu-staging](sources/v164-gpu-staging/) | 3 | .py × 3 |
| [v164-modem-staging](sources/v164-modem-staging/) | 7 | .h × 3, .py × 2, .sh × 1, .cpp × 1 |
| [v164-pas-staging](sources/v164-pas-staging/) | 4 | .cpp × 2, .py × 1, .inc × 1 |
| [v165-graphics-cellular](sources/v165-graphics-cellular/) | 9 | .py × 6, .sh × 2, .h × 1 |
| [v166-frame-sync](sources/v166-frame-sync/) | 7 | .sh × 3, .py × 3, .h × 1 |
| [v166-gpu-staging](sources/v166-gpu-staging/) | 2 | .py × 2 |
| [v166-modem-staging](sources/v166-modem-staging/) | 5 | .sh × 1, .py × 1, .cpp × 1, .patch × 1 |
| [v166-turnip-staging](sources/v166-turnip-staging/) | 4 | .h × 1, .cpp × 1, .py × 1, .patch × 1 |
| [v167-frame-pipeline](sources/v167-frame-pipeline/) | 7 | .sh × 3, .py × 3, .h × 1 |
| [v167-gpu-staging](sources/v167-gpu-staging/) | 5 | .py × 3, .cpp × 2 |
| [v168-bofree-staging](sources/v168-bofree-staging/) | 5 | .py × 3, .cpp × 2 |
| [v168-frame-latency](sources/v168-frame-latency/) | 8 | .sh × 4, .py × 3, .h × 1 |
| [v168-pool-staging](sources/v168-pool-staging/) | 5 | .py × 3, .cpp × 2 |
| [v169-freeze-recovery](sources/v169-freeze-recovery/) | 8 | .sh × 4, .py × 3, .h × 1 |
| [v170-display-staging](sources/v170-display-staging/) | 1 | .cpp × 1 |
| [v170-session-progress](sources/v170-session-progress/) | 9 | .sh × 4, .py × 4, .h × 1 |
| [v171-freeze-diagnostics](sources/v171-freeze-diagnostics/) | 11 | .py × 6, .sh × 4, .h × 1 |
| [v171-fts-staging](sources/v171-fts-staging/) | 3 | .c × 3 |
| [v171-present-staging](sources/v171-present-staging/) | 2 | .inc × 1, .cpp × 1 |
| [v171-runtime-input-check](sources/v171-runtime-input-check/) | 1 | .py × 1 |
| [v172-render-staging](sources/v172-render-staging/) | 5 | .py × 2, .inc × 2, .cpp × 1 |
| [v172-swipe-stability](sources/v172-swipe-stability/) | 11 | .py × 6, .sh × 4, .h × 1 |
| [v173-cache-staging](sources/v173-cache-staging/) | 4 | .cpp × 2, .py × 1, .inc × 1 |
| [v173-swipe-recovery](sources/v173-swipe-recovery/) | 11 | .py × 6, .sh × 4, .h × 1 |
| [v174-cellular](sources/v174-cellular/) | 10 | .py × 5, .sh × 4, .h × 1 |
| [v174-pas-staging](sources/v174-pas-staging/) | 3 | .cpp × 2, .inc × 1 |
| [v174-smem-staging](sources/v174-smem-staging/) | 2 | .cpp × 1, .c × 1 |
| [v174-stream-staging](sources/v174-stream-staging/) | 7 | .cpp × 2, .h × 2, .patch × 1, .sh × 1 |
| [v175-gpu-teardown-staging](sources/v175-gpu-teardown-staging/) | 3 | .cpp × 2, .inc × 1 |
| [v175-modem-staging](sources/v175-modem-staging/) | 2 | .cpp × 2 |
| [v175-surface-staging](sources/v175-surface-staging/) | 6 | .py × 3, .patch × 1, .inc × 1, .cpp × 1 |
| [v175-switcher-recovery](sources/v175-switcher-recovery/) | 12 | .py × 6, .sh × 5, .h × 1 |
| [v176-aoss-staging](sources/v176-aoss-staging/) | 1 | .cpp × 1 |
| [v176-prewarm-staging](sources/v176-prewarm-staging/) | 2 | .inc × 1, .cpp × 1 |
| [v176-switcher-guard](sources/v176-switcher-guard/) | 12 | .py × 6, .sh × 5, .h × 1 |
| [v176-switcher-staging](sources/v176-switcher-staging/) | 2 | .cpp × 1, .inc × 1 |
| [v177-aoss-staging](sources/v177-aoss-staging/) | 1 | .cpp × 1 |
| [v177-display-staging](sources/v177-display-staging/) | 1 | .py × 1 |
| [v177-frame-aoss](sources/v177-frame-aoss/) | 12 | .py × 6, .sh × 5, .h × 1 |
| [v178-display-staging](sources/v178-display-staging/) | 6 | .py × 5, .cpp × 1 |
| [v178-freeze-guard](sources/v178-freeze-guard/) | 7 | .py × 4, .sh × 2, .h × 1 |
| [v179-about-kernel-staging](sources/v179-about-kernel-staging/) | 1 | .inc × 1 |
| [v179-about-runtime](sources/v179-about-runtime/) | 1 | .py × 1 |
| [v179-about-trace](sources/v179-about-trace/) | 9 | .py × 6, .sh × 2, .h × 1 |
| [v179-injection-review](sources/v179-injection-review/) | 1 | .c × 1 |
| [v180-integration-review](sources/v180-integration-review/) | 2 | .c × 1, .py × 1 |
| [v180-settings-kernel-staging](sources/v180-settings-kernel-staging/) | 1 | .inc × 1 |
| [v180-storage-trace](sources/v180-storage-trace/) | 10 | .py × 7, .sh × 2, .h × 1 |
| [v181-display-patch](sources/v181-display-patch/) | 1 | .cpp × 1 |
| [v181-display-trace](sources/v181-display-trace/) | 7 | .py × 4, .sh × 2, .h × 1 |
| [v182-cellular](sources/v182-cellular/) | 6 | .py × 3, .sh × 2, .h × 1 |
| [v182-cellular-staging](sources/v182-cellular-staging/) | 2 | .sh × 1, .cpp × 1 |
| [v182-smp2p-staging](sources/v182-smp2p-staging/) | 2 | .patch × 1, .cpp × 1 |
| [v183-cellular](sources/v183-cellular/) | 7 | .py × 4, .sh × 2, .h × 1 |
| [v183-gpu-progress](sources/v183-gpu-progress/) | 2 | .inc × 1, .cpp × 1 |
| [v183-metal-staging](sources/v183-metal-staging/) | 1 | .cpp × 1 |
| [v183-smp2p-staging](sources/v183-smp2p-staging/) | 3 | .patch × 1, .cpp × 1, .c × 1 |
| [v184-cellular](sources/v184-cellular/) | 7 | .py × 4, .sh × 2, .h × 1 |
| [v184-modem-staging](sources/v184-modem-staging/) | 5 | .cpp × 4, .patch × 1 |
| [v184-touch-staging](sources/v184-touch-staging/) | 3 | .c × 2, .inc × 1 |
| [v184-ufs-staging](sources/v184-ufs-staging/) | 2 | .sh × 1, .cpp × 1 |
| [v185-board-review](sources/v185-board-review/) | 4 | .cpp × 3, .inc × 1 |
| [v185-cellular](sources/v185-cellular/) | 7 | .py × 4, .sh × 2, .h × 1 |
| [v185-modem-staging](sources/v185-modem-staging/) | 3 | .patch × 1, .sh × 1, .cpp × 1 |
| [v185-presenter-staging](sources/v185-presenter-staging/) | 2 | .inc × 1, .cpp × 1 |
| [v185-settings-staging](sources/v185-settings-staging/) | 2 | .c × 1, .m × 1 |
| [v186-aoss-staging](sources/v186-aoss-staging/) | 3 | .sh × 2, .patch × 1 |
| [v186-cellular](sources/v186-cellular/) | 12 | .py × 7, .sh × 4, .h × 1 |
| [v186-touch-staging](sources/v186-touch-staging/) | 3 | .c × 2, .inc × 1 |
| [v186-ufs-staging](sources/v186-ufs-staging/) | 4 | .patch × 2, .sh × 1, .cpp × 1 |
| [v187-bofree-review](sources/v187-bofree-review/) | 2 | .patch × 1, .py × 1 |
| [v187-cellular](sources/v187-cellular/) | 3 | .sh × 1, .py × 1, .h × 1 |
| [v187-display-staging](sources/v187-display-staging/) | 7 | .py × 3, .inc × 2, .cpp × 2 |
| [v187-metal-review](sources/v187-metal-review/) | 6 | .mm × 2, .py × 2, .patch × 1, .sh × 1 |
| [v187-pas-staging](sources/v187-pas-staging/) | 6 | .sh × 2, .py × 2, .cpp × 1, .md × 1 |
| [v187-rails-staging](sources/v187-rails-staging/) | 3 | .patch × 2, .sh × 1 |
| [v187-ramoops-staging](sources/v187-ramoops-staging/) | 1 | .py × 1 |
| [v187-turnip-review](sources/v187-turnip-review/) | 10 | .inc × 4, .patch × 2, .cpp × 2, .sh × 2 |
| [v188-candidate](sources/v188-candidate/) | 1 | .h × 1 |
| [v189-cellular-admission-staging](sources/v189-cellular-admission-staging/) | 8 | .md × 3, .py × 2, .patch × 1, .cpp × 1 |
| [v189-cellular-candidate](sources/v189-cellular-candidate/) | 1 | .h × 1 |
| [v190-metal-cache-staging](sources/v190-metal-cache-staging/) | 3 | .patch × 1, .md × 1, .py × 1 |
| [v190-scanout-retry-staging](sources/v190-scanout-retry-staging/) | 3 | .patch × 1, .md × 1, .py × 1 |
| [v191-metal-build-20261119b](sources/v191-metal-build-20261119b/) | 1 | .h × 1 |
| [v191-metal-cache-staging](sources/v191-metal-cache-staging/) | 2 | .patch × 1, .h × 1 |
| [v191-ttl-retry-candidate](sources/v191-ttl-retry-candidate/) | 1 | .h × 1 |
| [v192-gpu-ttl-candidate](sources/v192-gpu-ttl-candidate/) | 2 | .py × 2 |
| [v194-gpu-cellular-candidate](sources/v194-gpu-cellular-candidate/) | 119 | .py × 58, .patch × 48, .sh × 7, .cpp × 2 |
| [v195-fbcopy0-prewarm-off](sources/v195-fbcopy0-prewarm-off/) | 1 | .sh × 1 |
| [v195-pre-submit-abort](sources/v195-pre-submit-abort/) | 1 | .sh × 1 |
| [v195-pre-submit-abort-staging](sources/v195-pre-submit-abort-staging/) | 6 | .patch × 5, .md × 1 |
| [v196-gpu120-candidate](sources/v196-gpu120-candidate/) | 3 | .patch × 2, .sh × 1 |
| [v197-worker-build-v195-runtime](sources/v197-worker-build-v195-runtime/) | 4 | .sh × 2, .patch × 1, .py × 1 |
| [v198-scanout-retry-candidate](sources/v198-scanout-retry-candidate/) | 2 | .sh × 1, .py × 1 |
| [v199-display-claim-review](sources/v199-display-claim-review/) | 6 | .cpp × 4, .inc × 2 |
| [v199-icc-provider-validation](sources/v199-icc-provider-validation/) | 4 | .py × 3, .patch × 1 |
| [v199-menu-display-cellular](sources/v199-menu-display-cellular/) | 6 | .patch × 3, .sh × 1, .py × 1, .h × 1 |
| [v199-menu-release](sources/v199-menu-release/) | 2 | .py × 2 |
| [v200-turnip-ab-candidate](sources/v200-turnip-ab-candidate/) | 2 | .sh × 1, .h × 1 |
| [v200-turnip-timeout](sources/v200-turnip-timeout/) | 4 | .py × 3, .patch × 1 |
| [v201-capture-diagnostics](sources/v201-capture-diagnostics/) | 12 | .py × 4, .h × 4, .sh × 2, .c × 2 |
| [v201-desktop-freeze](sources/v201-desktop-freeze/) | 9 | .patch × 3, .py × 2, .sh × 1, .inc × 1 |
| [v201-metal-resource-wait](sources/v201-metal-resource-wait/) | 6 | .py × 3, .mm × 3 |
| [v201-stack-followup](sources/v201-stack-followup/) | 1 | .patch × 1 |
| [v202-capture-diagnostics](sources/v202-capture-diagnostics/) | 8 | .h × 4, .sh × 2, .py × 2 |
| [v202-image-identity](sources/v202-image-identity/) | 4 | .c × 3, .py × 1 |
| [v202-present-observer](sources/v202-present-observer/) | 7 | .py × 4, .cpp × 2, .patch × 1 |
| [v202-retired-swaps](sources/v202-retired-swaps/) | 3 | .cpp × 2, .py × 1 |
| [v202-swipe-recovery](sources/v202-swipe-recovery/) | 10 | .py × 5, .patch × 3, .sh × 1, .h × 1 |
| [v203-display-120hz](sources/v203-display-120hz/) | 8 | .patch × 3, .sh × 2, .py × 2, .h × 1 |
| [v203-display-timing](sources/v203-display-timing/) | 3 | .py × 2, .cpp × 1 |
| [v203-motion-bridge](sources/v203-motion-bridge/) | 3 | .sh × 2, .py × 1 |
| [v204-freeze-repair](sources/v204-freeze-repair/) | 3 | .py × 2, .h × 1 |
| [v204-freeze-repair-final](sources/v204-freeze-repair-final/) | 11 | .py × 7, .patch × 3, .h × 1 |
| [v204-freeze-telemetry](sources/v204-freeze-telemetry/) | 2 | .sh × 1, .h × 1 |
| [v204-gpu-freeze](sources/v204-gpu-freeze/) | 23 | .py × 10, .mm × 10, .patch × 3 |
| [v204-present-freeze](sources/v204-present-freeze/) | 2 | .py × 1, .patch × 1 |
| [v204-rpmh-active](sources/v204-rpmh-active/) | 2 | .cpp × 1, .py × 1 |
| [v205-app-telemetry](sources/v205-app-telemetry/) | 6 | .py × 2, .h × 2, .patch × 1, .sh × 1 |
| [v205-software-display](sources/v205-software-display/) | 12 | .py × 7, .patch × 2, .sh × 1, .h × 1 |
| [v205-ufs-poll](sources/v205-ufs-poll/) | 6 | .inc × 2, .sh × 2, .patch × 1, .cc × 1 |
| [v206-cadence](sources/v206-cadence/) | 4 | .py × 4 |
| [v206-cellular](sources/v206-cellular/) | 13 | .py × 4, .patch × 3, .inc × 2, .cpp × 2 |
| [v206-metal-analysis](sources/v206-metal-analysis/) | 10 | .py × 4, .sh × 3, .mm × 2, .h × 1 |
| [v206-modem-trial-build](sources/v206-modem-trial-build/) | 4 | .sh × 2, .py × 1, .h × 1 |
| [v206-optimized](sources/v206-optimized/) | 7 | .py × 3, .sh × 2, .patch × 1, .h × 1 |
| [v206-present](sources/v206-present/) | 3 | .py × 2, .cpp × 1 |
| [v207-cellular-shutdown](sources/v207-cellular-shutdown/) | 4 | .py × 3, .cpp × 1 |
| [v207-clock-review](sources/v207-clock-review/) | 3 | .py × 2, .md × 1 |
| [v207-metal-display](sources/v207-metal-display/) | 7 | .patch × 2, .sh × 2, .py × 2, .h × 1 |
| [v207-photos](sources/v207-photos/) | 1 | .rs × 1 |
| [v207-present](sources/v207-present/) | 7 | .py × 4, .cpp × 2, .inc × 1 |
| [v207-shutdown-trial-build](sources/v207-shutdown-trial-build/) | 3 | .sh × 1, .py × 1, .h × 1 |
| [v207-software-display](sources/v207-software-display/) | 6 | .sh × 3, .py × 2, .h × 1 |
| [v208-app-stall](sources/v208-app-stall/) | 5 | .py × 2, .h × 2, .sh × 1 |
| [v208-cellular-glink](sources/v208-cellular-glink/) | 5 | .py × 4, .c × 1 |
| [v208-modem-trial-build](sources/v208-modem-trial-build/) | 8 | .sh × 4, .patch × 2, .py × 1, .h × 1 |
| [v208-software-clock](sources/v208-software-clock/) | 6 | .py × 2, .c × 2, .inc × 1, .patch × 1 |
| [v208-software-display](sources/v208-software-display/) | 8 | .py × 5, .sh × 2, .h × 1 |
| [v209-cellular-version](sources/v209-cellular-version/) | 6 | .py × 4, .cpp × 2 |
| [v209-lowpower-review.4rwjhz6w](sources/v209-lowpower-review.4rwjhz6w/) | 4 | .h × 2, .cpp × 1, .py × 1 |
| [v209-metal-display](sources/v209-metal-display/) | 10 | .py × 5, .sh × 3, .patch × 1, .h × 1 |
| [v209-metal-shadows](sources/v209-metal-shadows/) | 13 | .py × 8, .rs × 4, .sh × 1 |
| [v209-modem-version-build](sources/v209-modem-version-build/) | 4 | .patch × 1, .py × 1, .sh × 1, .h × 1 |
| [v209-version-intake-20261123-184101.0y8aus1g](sources/v209-version-intake-20261123-184101.0y8aus1g/) | 2 | .c × 2 |
| [v210-app-stall](sources/v210-app-stall/) | 5 | .h × 3, .sh × 1, .py × 1 |
| [v210-display-pas-preflight](sources/v210-display-pas-preflight/) | 4 | .cpp × 2, .patch × 1, .py × 1 |
| [v210-metal-display](sources/v210-metal-display/) | 8 | .py × 3, .sh × 3, .patch × 1, .h × 1 |
| [v210-metal-ipc-audit](sources/v210-metal-ipc-audit/) | 7 | .cc × 5, .py × 1, .md × 1 |
| [v210-music-present](sources/v210-music-present/) | 1 | .py × 1 |
| [v210-target-exec](sources/v210-target-exec/) | 1 | .inc × 1 |
| [v211-cpu-demand](sources/v211-cpu-demand/) | 8 | .py × 4, .sh × 2, .patch × 1, .h × 1 |
| [v212-cellular-work](sources/v212-cellular-work/) | 2 | .cpp × 1, .py × 1 |
| [v212-display-audit](sources/v212-display-audit/) | 12 | .py × 6, .inc × 3, .patch × 1, .cpp × 1 |
| [v212-display-work](sources/v212-display-work/) | 4 | .cc × 2, .cpp × 1, .py × 1 |
| [v212-integrated](sources/v212-integrated/) | 14 | .patch × 6, .py × 6, .sh × 1, .h × 1 |
| [v212-transitions-intake-20261123-194124.xilty_0c](sources/v212-transitions-intake-20261123-194124.xilty_0c/) | 1 | .py × 1 |
| [v212-turnip-waitany](sources/v212-turnip-waitany/) | 5 | .py × 2, .cc × 2, .h × 1 |
| [v213-cell-work](sources/v213-cell-work/) | 4 | .py × 2, .patch × 1, .cpp × 1 |
| [v213-cpu-work](sources/v213-cpu-work/) | 7 | .py × 4, .patch × 2, .h × 1 |
| [v213-freeze-intake-20261123-200213.RRFufO](sources/v213-freeze-intake-20261123-200213.RRFufO/) | 1 | .py × 1 |
| [v213-host-sync](sources/v213-host-sync/) | 5 | .py × 3, .patch × 1, .cpp × 1 |
| [v213-return-work](sources/v213-return-work/) | 3 | .py × 3 |
| [v213-tap-work](sources/v213-tap-work/) | 2 | .py × 2 |
| [v213-unified](sources/v213-unified/) | 9 | .py × 4, .sh × 4, .h × 1 |
| [v214-cell-work](sources/v214-cell-work/) | 5 | .py × 3, .patch × 1, .cpp × 1 |
| [v214-cpu-work](sources/v214-cpu-work/) | 7 | .py × 4, .patch × 1, .cpp × 1, .cc × 1 |
| [v214-freeze-work](sources/v214-freeze-work/) | 6 | .mm × 2, .py × 2, .patch × 1, .rs × 1 |
| [v214-transition-work](sources/v214-transition-work/) | 9 | .py × 3, .c × 3, .h × 2, .patch × 1 |
| [v214-unified](sources/v214-unified/) | 11 | .py × 6, .sh × 3, .patch × 1, .h × 1 |
| [v215-cell-work](sources/v215-cell-work/) | 5 | .py × 3, .patch × 1, .cpp × 1 |
| [v215-stability-work](sources/v215-stability-work/) | 2 | .py × 2 |
| [v215-terminal-work](sources/v215-terminal-work/) | 14 | .py × 5, .c × 4, .h × 3, .md × 1 |
| [v215-unified](sources/v215-unified/) | 8 | .py × 4, .sh × 3, .h × 1 |
| [v216-cell-work](sources/v216-cell-work/) | 9 | .py × 6, .patch × 1, .inc × 1, .cpp × 1 |
| [v216-diag-work](sources/v216-diag-work/) | 4 | .py × 2, .h × 1, .patch × 1 |
| [v216-fence-work](sources/v216-fence-work/) | 2 | .py × 1, .cc × 1 |
| [v216-gate-work](sources/v216-gate-work/) | 4 | .c × 2, .inc × 1, .patch × 1 |
| [v216-map-receipt-work](sources/v216-map-receipt-work/) | 5 | .cpp × 2, .py × 2, .patch × 1 |
| [v216-perf-work](sources/v216-perf-work/) | 2 | .py × 2 |
| [v216-session-intake](sources/v216-session-intake/) | 1 | .py × 1 |
| [v216-unified](sources/v216-unified/) | 10 | .py × 5, .sh × 3, .patch × 1, .h × 1 |
| [v217-cell-work](sources/v217-cell-work/) | 6 | .py × 5, .patch × 1 |
| [v217-gpu-work](sources/v217-gpu-work/) | 2 | .py × 1, .sh × 1 |
| [v217-render-work](sources/v217-render-work/) | 7 | .py × 3, .md × 1, .inc × 1, .c × 1 |
| [v217-unified](sources/v217-unified/) | 11 | .py × 6, .sh × 3, .patch × 1, .h × 1 |
| [v217-usb-work](sources/v217-usb-work/) | 2 | .c × 2 |
| [v217-witness-work](sources/v217-witness-work/) | 6 | .patch × 2, .py × 2, .c × 1, .sh × 1 |
| [v218-cell-work](sources/v218-cell-work/) | 9 | .py × 6, .patch × 1, .cpp × 1, .inc × 1 |
| [v218-launch-work](sources/v218-launch-work/) | 16 | .c × 7, .py × 3, .sh × 2, .cpp × 2 |
| [v218-rate-work](sources/v218-rate-work/) | 1 | .py × 1 |
| [v218-surface-work](sources/v218-surface-work/) | 12 | .py × 5, .cpp × 4, .h × 1, .patch × 1 |
| [v218-transition-work](sources/v218-transition-work/) | 5 | .py × 3, .c × 1, .patch × 1 |
| [v218-unified](sources/v218-unified/) | 9 | .py × 5, .sh × 3, .h × 1 |
| [v219-cell-work](sources/v219-cell-work/) | 8 | .py × 5, .patch × 1, .inc × 1, .cpp × 1 |
| [v219-display-work](sources/v219-display-work/) | 5 | .c × 2, .py × 2, .patch × 1 |
| [v219-freeze-gpu](sources/v219-freeze-gpu/) | 1 | .py × 1 |
| [v219-freeze-timeline](sources/v219-freeze-timeline/) | 3 | .py × 2, .sh × 1 |
| [v219-freeze-ui](sources/v219-freeze-ui/) | 2 | .py × 2 |
| [v219-frozen-swipe-20261124-123631-odvj7gdh](sources/v219-frozen-swipe-20261124-123631-odvj7gdh/) | 3 | .py × 2, .c × 1 |
| [v219-history-capture-work](sources/v219-history-capture-work/) | 3 | .py × 2, .sh × 1 |
| [v219-rate-work](sources/v219-rate-work/) | 6 | .py × 5, .sh × 1 |
| [v219-spare-work](sources/v219-spare-work/) | 11 | .py × 5, .cpp × 3, .inc × 2, .patch × 1 |
| [v219-ui-work](sources/v219-ui-work/) | 12 | .py × 5, .h × 4, .patch × 2, .c × 1 |
| [v219-unified](sources/v219-unified/) | 12 | .py × 6, .sh × 3, .patch × 2, .h × 1 |
| [v220-cell-work](sources/v220-cell-work/) | 4 | .py × 2, .patch × 1, .cpp × 1 |
| [v220-collector-work](sources/v220-collector-work/) | 4 | .py × 1, .patch × 1, .h × 1, .sh × 1 |
| [v220-content-work](sources/v220-content-work/) | 4 | .inc × 2, .sh × 1, .patch × 1 |
| [v220-display-work](sources/v220-display-work/) | 12 | .cpp × 5, .py × 3, .c × 2, .md × 1 |
| [v220-history-work](sources/v220-history-work/) | 4 | .py × 3, .sh × 1 |
| [v220-swap-work](sources/v220-swap-work/) | 1 | .py × 1 |
| [v220-unified](sources/v220-unified/) | 18 | .py × 9, .sh × 3, .patch × 2, .cpp × 2 |
| [v221-cadence-work](sources/v221-cadence-work/) | 13 | .rs × 6, .py × 6, .patch × 1 |
| [v221-cellular-work](sources/v221-cellular-work/) | 5 | .py × 2, .patch × 1, .cpp × 1, .inc × 1 |
| [v221-channel-work](sources/v221-channel-work/) | 3 | .py × 3 |
| [v221-driver-work](sources/v221-driver-work/) | 15 | .py × 8, .patch × 4, .mm × 2, .inc × 1 |
| [v221-graphics-work](sources/v221-graphics-work/) | 6 | .py × 3, .mm × 2, .patch × 1 |
| [v221-history-work](sources/v221-history-work/) | 4 | .py × 3, .sh × 1 |
| [v221-intake](sources/v221-intake/) | 1 | .py × 1 |
| [v221-pack-work](sources/v221-pack-work/) | 6 | .py × 5, .sh × 1 |
| [v221-unified](sources/v221-unified/) | 20 | .py × 12, .patch × 3, .sh × 3, .inc × 1 |
| [v221-wifi-work](sources/v221-wifi-work/) | 10 | .py × 6, .patch × 3, .cpp × 1 |
| [v222-board-work](sources/v222-board-work/) | 8 | .py × 4, .patch × 2, .sh × 1, .c × 1 |
| [v222-cadence-work](sources/v222-cadence-work/) | 6 | .py × 3, .patch × 1, .cpp × 1, .inc × 1 |
| [v222-channel-work](sources/v222-channel-work/) | 3 | .py × 3 |
| [v222-graphics-work](sources/v222-graphics-work/) | 7 | .py × 4, .cpp × 2, .patch × 1 |
| [v222-history-work](sources/v222-history-work/) | 4 | .py × 3, .sh × 1 |
| [v222-intake](sources/v222-intake/) | 2 | .py × 2 |
| [v222-pack-work](sources/v222-pack-work/) | 5 | .py × 5 |
| [v222-radio-work](sources/v222-radio-work/) | 5 | .py × 3, .patch × 1, .inc × 1 |
| [v222-unified](sources/v222-unified/) | 15 | .py × 8, .patch × 3, .sh × 3, .h × 1 |
| [v222-wifi-work](sources/v222-wifi-work/) | 4 | .py × 2, .patch × 1, .cpp × 1 |
| [v223-display-work](sources/v223-display-work/) | 6 | .py × 4, .patch × 1, .cpp × 1 |
| [v223-history-work](sources/v223-history-work/) | 4 | .py × 3, .sh × 1 |
| [v223-intake](sources/v223-intake/) | 2 | .py × 2 |
| [v223-navcpu-fallback](sources/v223-navcpu-fallback/) | 5 | .m × 2, .py × 2, .patch × 1 |
| [v223-pack-work](sources/v223-pack-work/) | 17 | .py × 13, .patch × 2, .sh × 2 |
| [v223-radio-work](sources/v223-radio-work/) | 10 | .py × 5, .patch × 2, .inc × 2, .cpp × 1 |
| [v223-render-work](sources/v223-render-work/) | 9 | .py × 6, .rs × 2, .patch × 1 |
| [v223-settings-work](sources/v223-settings-work/) | 7 | .sh × 2, .py × 2, .patch × 1, .c × 1 |
| [v223-uicpu-build](sources/v223-uicpu-build/) | 3 | .py × 3 |
| [v223-uicpu-work](sources/v223-uicpu-work/) | 5 | .c × 2, .patch × 1, .py × 1, .m × 1 |
| [v223-unified](sources/v223-unified/) | 15 | .py × 10, .sh × 3, .patch × 1, .h × 1 |
| [v223-wifi-work](sources/v223-wifi-work/) | 6 | .py × 4, .patch × 1, .cpp × 1 |
| [v224-direct-work](sources/v224-direct-work/) | 7 | .inc × 3, .py × 2, .cpp × 1, .patch × 1 |
| [v224-display-work](sources/v224-display-work/) | 8 | .py × 3, .cpp × 2, .patch × 1, .h × 1 |
| [v224-history-work](sources/v224-history-work/) | 4 | .py × 3, .sh × 1 |
| [v224-intake](sources/v224-intake/) | 1 | .py × 1 |
| [v224-pack-work](sources/v224-pack-work/) | 13 | .py × 9, .sh × 3, .patch × 1 |
| [v224-present-work](sources/v224-present-work/) | 6 | .py × 2, .inc × 1, .c × 1, .swift × 1 |
| [v224-radio-work](sources/v224-radio-work/) | 11 | .py × 7, .patch × 2, .inc × 1, .cpp × 1 |
| [v224-settings-work](sources/v224-settings-work/) | 9 | .py × 6, .patch × 1, .h × 1, .cc × 1 |
| [v224-unified](sources/v224-unified/) | 13 | .py × 8, .sh × 3, .patch × 1, .h × 1 |
| [v224-wifi-work](sources/v224-wifi-work/) | 9 | .py × 5, .inc × 2, .patch × 1, .cpp × 1 |
| [v225-app-audit](sources/v225-app-audit/) | 9 | .py × 4, .inc × 2, .m × 2, .patch × 1 |
| [v225-freeze-work](sources/v225-freeze-work/) | 1 | .py × 1 |
| [v225-history-work](sources/v225-history-work/) | 4 | .py × 3, .sh × 1 |
| [v225-import-work](sources/v225-import-work/) | 8 | .cpp × 3, .py × 3, .patch × 2 |
| [v225-intake](sources/v225-intake/) | 4 | .py × 3, .patch × 1 |
| [v225-pack-work](sources/v225-pack-work/) | 15 | .py × 11, .sh × 2, .patch × 2 |
| [v225-radio-work](sources/v225-radio-work/) | 6 | .py × 4, .patch × 1, .cpp × 1 |
| [v225-reclaim-review](sources/v225-reclaim-review/) | 3 | .patch × 1, .py × 1, .cpp × 1 |
| [v225-settings-incident](sources/v225-settings-incident/) | 1 | .py × 1 |
| [v225-settings-return](sources/v225-settings-return/) | 21 | .m × 7, .h × 5, .c × 4, .py × 3 |
| [v225-settings-sampler](sources/v225-settings-sampler/) | 9 | .py × 4, .sh × 2, .patch × 1, .c × 1 |
| [v225-unified](sources/v225-unified/) | 14 | .py × 9, .sh × 3, .patch × 1, .h × 1 |
| [v225-wifi-work](sources/v225-wifi-work/) | 6 | .py × 3, .cpp × 2, .patch × 1 |
| [v226-adsp-work](sources/v226-adsp-work/) | 6 | .py × 4, .patch × 1, .cpp × 1 |
| [v226-battery-work](sources/v226-battery-work/) | 9 | .patch × 4, .cpp × 4, .h × 1 |
| [v226-display-work](sources/v226-display-work/) | 8 | .cpp × 4, .py × 3, .patch × 1 |
| [v226-fence-work](sources/v226-fence-work/) | 4 | .py × 3, .patch × 1 |
| [v226-gpu-work](sources/v226-gpu-work/) | 13 | .py × 8, .patch × 4, .cpp × 1 |
| [v226-history-work](sources/v226-history-work/) | 4 | .py × 3, .sh × 1 |
| [v226-intake](sources/v226-intake/) | 3 | .py × 3 |
| [v226-locator-receipt-work](sources/v226-locator-receipt-work/) | 3 | .py × 2, .patch × 1 |
| [v226-locator-work](sources/v226-locator-work/) | 8 | .py × 3, .inc × 2, .patch × 1, .cpp × 1 |
| [v226-pack-work](sources/v226-pack-work/) | 17 | .py × 14, .sh × 3 |
| [v226-pas1-work](sources/v226-pas1-work/) | 6 | .patch × 2, .py × 2, .cpp × 2 |
| [v226-pp-work](sources/v226-pp-work/) | 5 | .py × 2, .cpp × 2, .patch × 1 |
| [v226-radio-work](sources/v226-radio-work/) | 6 | .py × 3, .patch × 2, .cpp × 1 |
| [v226-unified](sources/v226-unified/) | 16 | .py × 10, .sh × 3, .patch × 2, .h × 1 |
| [v226-wifi-work](sources/v226-wifi-work/) | 7 | .py × 5, .patch × 1, .cpp × 1 |
| [v227-analysis](sources/v227-analysis/) | 15 | .py × 8, .cpp × 3, .patch × 1, .c × 1 |
| [v227-display-work](sources/v227-display-work/) | 7 | .py × 3, .cpp × 2, .patch × 1, .c × 1 |
| [v227-dpu-work](sources/v227-dpu-work/) | 14 | .py × 8, .cpp × 3, .patch × 2, .md × 1 |
| [v227-history-work](sources/v227-history-work/) | 1 | .sh × 1 |
| [v227-input-work](sources/v227-input-work/) | 12 | .py × 6, .patch × 3, .h × 1, .cc × 1 |
| [v227-intake](sources/v227-intake/) | 3 | .py × 2, .sh × 1 |
| [v227-metal-work](sources/v227-metal-work/) | 6 | .py × 4, .patch × 1, .cpp × 1 |
| [v227-pack-work](sources/v227-pack-work/) | 17 | .py × 12, .sh × 5 |
| [v227-turnip-pack-work](sources/v227-turnip-pack-work/) | 2 | .py × 2 |
| [v227-unified](sources/v227-unified/) | 15 | .py × 9, .sh × 3, .patch × 2, .h × 1 |
| [v228-analysis](sources/v228-analysis/) | 1 | .py × 1 |
| [v228-intake](sources/v228-intake/) | 7 | .sh × 3, .h × 2, .cc × 2 |
| [v228-unified](sources/v228-unified/) | 4 | .py × 2, .sh × 1, .h × 1 |
| [v228-wifi-work](sources/v228-wifi-work/) | 2 | .py × 2 |
| [v229-unified](sources/v229-unified/) | 5 | .py × 2, .sh × 2, .h × 1 |
| [v230-unified](sources/v230-unified/) | 5 | .py × 2, .sh × 2, .h × 1 |
| [v231-unified](sources/v231-unified/) | 5 | .py × 2, .sh × 2, .h × 1 |
| [v232-intake](sources/v232-intake/) | 16 | .h × 15, .sh × 1 |
| [v232-unified](sources/v232-unified/) | 4 | .sh × 2, .py × 1, .h × 1 |
| [v233-intake](sources/v233-intake/) | 4 | .sh × 2, .py × 1, .c × 1 |
| [v233-unified](sources/v233-unified/) | 6 | .py × 3, .sh × 2, .h × 1 |
| [v234-intake](sources/v234-intake/) | 4 | .sh × 2, .py × 1, .c × 1 |
| [v234-unified](sources/v234-unified/) | 6 | .py × 3, .sh × 2, .h × 1 |
| [v235-intake](sources/v235-intake/) | 2 | .sh × 2 |
| [v235-unified](sources/v235-unified/) | 4 | .sh × 2, .py × 1, .h × 1 |
| [v236-intake](sources/v236-intake/) | 2 | .sh × 2 |
| [v236-unified](sources/v236-unified/) | 2 | .sh × 1, .h × 1 |
| [v237-intake](sources/v237-intake/) | 4 | .sh × 4 |
| [v237-unified](sources/v237-unified/) | 2 | .sh × 1, .h × 1 |
| [v238-intake](sources/v238-intake/) | 3 | .sh × 3 |
| [v238-unified](sources/v238-unified/) | 2 | .sh × 1, .h × 1 |
| [v239-intake](sources/v239-intake/) | 2 | .sh × 2 |
| [v239-unified](sources/v239-unified/) | 2 | .sh × 1, .h × 1 |
| [v240-unified](sources/v240-unified/) | 2 | .sh × 1, .h × 1 |
| [v241-intake](sources/v241-intake/) | 5 | .diff × 3, .sh × 2 |
| [v241-unified](sources/v241-unified/) | 2 | .sh × 1, .h × 1 |
| [v242-intake](sources/v242-intake/) | 11 | .diff × 8, .sh × 3 |
| [v242-unified](sources/v242-unified/) | 2 | .sh × 1, .h × 1 |
| [v243-intake](sources/v243-intake/) | 4 | .sh × 4 |
| [v243-unified](sources/v243-unified/) | 2 | .sh × 1, .h × 1 |
| [v244-intake](sources/v244-intake/) | 1 | .sh × 1 |
| [v244-unified](sources/v244-unified/) | 2 | .sh × 1, .h × 1 |
| [v245-intake](sources/v245-intake/) | 2 | .sh × 2 |
| [v245-unified](sources/v245-unified/) | 2 | .sh × 1, .h × 1 |
| [v246-intake](sources/v246-intake/) | 2 | .sh × 2 |
| [v246-unified](sources/v246-unified/) | 2 | .sh × 1, .h × 1 |
| [v247-intake](sources/v247-intake/) | 8 | .sh × 7, .py × 1 |
| [v247-unified](sources/v247-unified/) | 2 | .sh × 1, .h × 1 |
| [v248-intake](sources/v248-intake/) | 4 | .sh × 4 |
| [v249-intake](sources/v249-intake/) | 4 | .sh × 4 |
