# Thor v294 的 SIM PIN 输入入口

v292 真机的卡槽 1 已完成 UIM 会话激活，随后五次报告 PIN1 待输入、剩余 3 次。v293 只修复设置的套餐缓存刷新，其 SIM 状态面板只有查看状态和跳往蜂窝首页的动作。本次源代码核对时，Mac 上最新的真机采集仍属于 v292。

22H374 系统卷内的 SIMSetupUIService.app 声明了可呈现的 TSSIMUnlockViewController，并带有 PIN 解锁流程。与该系统匹配的 arm64 缓存包含 CoreTelephonyClient 的 promptForSIMUnlock:completion: 和 CTXPCServiceSubscriptionContext 的 contextWithSlot:。前者发送异步呈现请求，并通过单参数回调报告错误。SIMPasscodeTelephonySettings.bundle 内还含有修改密码和切换锁卡保护的不同流程，本次入口只请求系统显示解锁窗口。

在设置的导航栏点「输入 SIM PIN」或「SIM 卡与 PIN」，再点「卡槽 1 · 输入 SIM PIN」。两个卡槽独立判断，用户点击后再读一次基带快照。当前卡必须是已选择的 SIM/USIM 应用，应用状态和有效 PIN 状态都指向 PIN 待验证，且剩余次数不为零。卡槽地址由 CoreTelephony 创建，再核对返回的 slotID。无须先等待蜂窝首页或获取已激活的运营商套餐列表。

系统负责密码键盘和验证。设置组件只传卡槽地址与回调，不接触密码、PUK 或卡号。回执包括 requested、unavailable、service-error、acknowledged 和 no-presentation-confirmed。acknowledged 仅表示接口回调成功。收到回复或打开设置面板均不足以证明密码窗口已出现、密码已通过或网络已注册。设置持续在前台且 8 秒内未确认系统弹窗时可重新查看状态，由用户选择重试。离开前台会取消此轮界面提示。

源代码在 thor/libraries/settings/base/sim_status.m 和 sim_prompt.h，Foundation 回归在 thor/libraries/settings/hosttest/sim_prompt.m。回归覆盖双卡分流、错误上报、卡槽不匹配、解锁、PUK、零次、无卡、无效快照及系统入口不可用，使用测试替身，不调用真实电话服务。
