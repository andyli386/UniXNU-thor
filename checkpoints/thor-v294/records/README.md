# Thor v294 的 SIM PIN 输入入口

v292 真机的卡槽 1 已完成 UIM 会话激活，随后五次报告 PIN1 待输入、剩余 3 次。v293 只修复设置的套餐缓存刷新，其 SIM 状态面板只有查看状态和跳往蜂窝首页的动作。本次源代码核对时，Mac 上最新的真机采集仍属于 v292。

22H374 系统卷内的 SIMSetupUIService.app 声明了可呈现的 TSSIMUnlockViewController，并带有 PIN 解锁流程。与该系统匹配的 arm64 缓存包含 CoreTelephonyClient 的 promptForSIMUnlock:completion: 和 CTXPCServiceSubscriptionContext 的 contextWithSlot:。前者发送异步呈现请求，并通过单参数回调报告错误。SIMPasscodeTelephonySettings.bundle 内还含有修改密码和切换锁卡保护的不同流程，本次入口只请求系统显示解锁窗口。

在设置的导航栏点「输入 SIM PIN」或「SIM 卡与 PIN」，再点「卡槽 1 · 输入 SIM PIN」。两个卡槽独立判断，用户点击后再读一次基带快照。当前卡必须是已选择的 SIM/USIM 应用，应用状态和有效 PIN 状态都指向 PIN 待验证，且剩余次数不为零。卡槽地址由 CoreTelephony 创建，再核对返回的 slotID。无须先等待蜂窝首页或获取已激活的运营商套餐列表。

系统负责密码键盘和验证。设置组件只传卡槽地址与回调，不接触密码、PUK 或卡号。回执包括 requested、unavailable、service-error、acknowledged 和 no-presentation-confirmed。acknowledged 仅表示接口回调成功。收到回复或打开设置面板均不足以证明密码窗口已出现、密码已通过或网络已注册。设置持续在前台且 8 秒内未确认系统弹窗时可重新查看状态，由用户选择重试。离开前台会取消此轮界面提示。

源代码在 thor/libraries/settings/base/sim_status.m 和 sim_prompt.h，Foundation 回归在 thor/libraries/settings/hosttest/sim_prompt.m。回归覆盖双卡分流、错误上报、卡槽不匹配、解锁、PUK、零次、无卡、无效快照及系统入口不可用，使用测试替身，不调用真实电话服务。

## 发布验证

蜂窝回归 350 项和设置启动列表 9 项通过，PIN 入口的主机路由与服务错误回传通过。首次模拟器实测在模拟的卡槽 1 PIN 状态下显示剩余 3 次和「卡槽 1 · 输入 SIM PIN」，并显示测试电话服务的错误提示。最初的默认按钮曾短暂只显示「SIM 状态」，最终构建将其改成「SIM 卡与 PIN」，确认锁卡后为「输入 SIM PIN」。

打包器原来在推算系统补丁的 FAT 偏移时重复运行同一组主机测试。在高负载下，原有采样器主机测试间歇性失败；完整日志定位到检查 2 毫秒时段内的线程 CPU 时间。打包器现先确定最终布局，再运行全部 5 组原始测试，全部通过后才发布。新构建、现有镜像和测试失败会阻止发布三个流程另有验证。

镜像 images/v294-unified/boot-thor-unixnu-v294-unified.img，共 96591872 字节，SHA-256 为 0c7c3eb355d391a74af3df2705eef367ca431bacb71db3bc1ade201115e696cd，内核 UUID 为 DF56C365-21A9-3641-9BBC-36F4C6BE59D6。加载器在 v294 和已安装 v287 的系统卷副本上均核对 147 个块已匹配、0 个待写。发布时 Mac mini 的 fastboot 和 ADB 均未枚举到手机，未启动 v294。真机原生键盘、解锁和入网待分别确认。

最终版界面于 12 月 4 日 13:19 在 iOS 27 模拟器的独立测试应用中复验。导航栏显示「SIM 卡与 PIN」，模拟卡槽 1 显示「卡槽 1 · 输入 SIM PIN」且剩余 3 次，无卡的卡槽 2 没有输入动作。模拟电话服务拒绝请求时，面板显示「系统电话服务未能打开该卡的 PIN 输入窗口」。这是实际 UIKit 控件和测试替身的结果，未调用真卡验证。
