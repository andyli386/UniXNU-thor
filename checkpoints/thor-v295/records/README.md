# Thor v295 设置窗口的 SIM 卡入口

12 月 4 日，v294 的 fastboot 回执记录镜像已临时启动。用户进入设置后没有看到 SIM 卡入口。v294 设置组件将按钮追加到当前控制器的导航栏，并要求当前场景处于 active 状态。之前的模拟器用例直接调用组件的激活方法，且给测试页面提供可见导航栏，未覆盖用户遇到的界面。

v295 在设置内容窗口底部显示「SIM 卡与 PIN」。它为页面预留 52 点，并提供高 44 点的触控区域。设置窗口可用后即可看到入口。点开时才读取基带快照。有有效卡槽和 PIN 待验证状态时，面板提供「卡槽 N · 输入 SIM PIN」，由系统电话服务负责呈现密码输入。无有效快照时面板说明正在等待基带。设置进程的回执用 registered、awaiting-window、attached、tapped 区分初始化、窗口未就绪、入口已挂载和用户点击。

相关实现为 thor/libraries/settings/base/sim_status.m。thor/tests/settings-entry/run.py 在已启动的 iOS 模拟器上执行回归，参数为模拟器 UDID 和结果目录。它使用真实 UIKit 与替代的卡状态数据，从冷启动注册进入，检查无导航栏的首个窗口、无快照、替换主窗口、隐藏导航栏、底部安全区、按钮唯一性、可点击区域和锁卡的菜单。测试通过后 result.txt 包含 PASS。测试不会请求验证真实 SIM 凭据。

## 构建与验证

Mac mini 于 12 月 4 日构建并校验 images/v295-unified/boot-thor-unixnu-v295-unified.img，共 96591872 字节，SHA-256 为 cec372616ac23c9523d9f6efdc9cb420b52b88e5d5e6a7e803b26887ecc884a5，内核 UUID 为 959026F6-A4C1-3A46-B5DE-EA98C50764CF。350 项蜂窝回归、9 项设置启动检查、设置主机回归、独立 iOS 27 模拟器入口用例和全部 5 组发布测试通过。加载器分别检查 v295 与在机 v287 对应的镜像，两次均为 147 个块内容已匹配、0 个待写。

截至发布，Mac 能枚举到手机的 fastboot 接口，但 getvar product 超时，v294 的 Recovery 临时启动也遇到 USB 传输中断。尚无匹配 v294 内核的回收日志。上述界面结果来自模拟器，真机 PIN 窗口待验证。
