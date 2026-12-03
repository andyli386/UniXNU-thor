# Thor v291 蜂窝设置

## v290 真机

Mac mini 于 2026-12-03 19:56 完成 Recovery 只读采集，原件在 work/v290-bringup/capture-20261203-195615。完整控制台为 7,653,784 字节，采集器确认零写入。隔离出的控制台含 v290 的内核编译时间，两个 watchdog 报告与日志中的启动标识 04046FEA-2524-4B15-8C16-9040E376CBDF 一致。

卡槽 1 首次 UIM 激活成功，此后 21 次报告需要 PIN1，剩余 3 次。20 次 NAS 查询均为搜网，电路和分组域均未附着。DMS 接受模式事件订阅（result=0、error=0），本次未出现启动完成后的模式变化事件。缺少与设置开关对应的操作时间戳。

- 设置进程 607 的 12、18、35 秒采样以及 60 秒 scene-update watchdog 的主线程都在同一处等待。按与设备共享缓存 UUID 匹配的 22H374 符号，PSUICellularController 初始化时调用 PSUICarrierSpaceManager.refresh、supportsSweetgum、capabilities 后在信号量上等待。报告标记为后台场景更新。
- 设置进程 691 在进入关于本机时，5、12、18 秒采样以及退出超时栈都显示 PSGAboutDataSource.loadSpecifiers 调用 PSUICellularPlanManagerCache.isActivationCodeFlowSupported、_fetchPlanItemsIfNeeded、CTCellularPlanManager.planItemsShouldUpdate:，在同步 XPC 应答中等待。随后触发 5 秒退出 watchdog。另一次进程 659 的退出由应用切换器发起。
- Recovery 电池读数 39.4°C。CommCenter 的启动告警为约 16 秒内唤醒 45,148 次。49 个记录到触摸的 1 秒样本里，帧数中位数为 50；39 个样本中 backboardd 占用最多 CPU。样本的操作负载未标准化。
- 一次点亮使用首帧且无超时，预置亮度 4，随后约 192 ms 到达 1223。解锁的 Mercury 动画实际按 15 Hz 请求。日志没有屏幕光学测量。

## 设置适配

v291 修改 libpong-settings-v185.dylib。蜂窝页和关于本机页在主线程构建时，如果基带的完整快照确认只有 PIN/PUK 锁定的 SIM 应用，当前页面跳过运营商附加功能及激活码功能的同步可用性查询。两处入口均已用 22H374 的 Objective-C 签名验证为无参数布尔查询。辅助线程与有可用或未确定状态 SIM 的设备执行原查询。该适配只涉及设置页面的可选功能，未实现密码提交、网络注册或语音。

复核材料保存在 work/v291-bringup：symbols.txt、abi-verified.txt、test-plan.rc、serve.log，以及最终镜像和临时启动回执。主机测试覆盖双卡、状态冲突、未知状态、解锁、类型不符、继承方法以及后台线程。

## 构建与临时启动

蜂窝主机回归通过 350 项，最终镜像的 5 组发布测试全部通过。加载器在候选 v291 和已安装 v287 的系统卷副本上均核对了 147 个已匹配块、0 个待写块。镜像 boot-thor-unixnu-v291-unified.img 大小 96,591,872 字节，SHA-256 为 6e88c0a69c68b628b1ccdb709b1f2338c092960bd25e988ed5beb7d3e87d7c72，内核 UUID 为 8329213F-1E0E-38D6-A118-8946EF3E84E8。fastboot 发送及临时启动返回 OKAY，离开 fastboot 的时间为 2026-12-03T20:16:05+08:00。蜂窝和关于本机页面是否恢复、SIM 状态及网络注册情况需下一次真机采样确认。
