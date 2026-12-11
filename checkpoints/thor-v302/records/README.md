# Thor v301 真机接续与 v302 代码

v301 在 2026-12-05 14:21:58（上海）离开 fastboot。本次回到 bootloader 后，首轮 Recovery 发送器在取得接口前退出；重新获取同一目标后，完整临时 Recovery 镜像被接受。14:32:32 的采集验证存储写入、丢弃计数未变化。独立控制台 2,065,690 字节，内核 UUID 9D1C5741-14AC-316D-B2F1-CB97395BA62F，运行会话 CEC76691-7F5D-41AE-875D-B712D4E59AA5。

- UIM 卡槽 1 事务 8 成功，result=0、error=0。15 次采样为 PIN1 待验证，PIN/PUK 剩余 3/10。18 次成功的 NAS Get Serving System 应答均为搜网和 CS/PS 未附着。
- Settings PID 329 的两次点击均发起一次订阅读取和一次新连接重试，4 次读取都返回 Cocoa 4097，未获得原生密码窗口受理。IOKit 查询显示板级服务和 IOResources 存在，两个原生 PCI 服务为空。设置进程电话能力 moduleType=0、supportsCellRadio=0。与该次会话匹配的 CommCenter PID 66 日志确认 NoBBRadioModule 启动，38 条记录指出订阅没有 personality。
- 未见设置退出，16 个诊断报告的内容与上一轮相同。Recovery 电池 40.8°C。v301 有多个进程启动早期频繁唤醒 CPU，尚无依据将持续发热归因于其中某一个。
- v301 在 +19.839 秒记录 USB 交接第一阶段 EFI_NOT_FOUND；Mac 五分钟内 0 个 Thor CDC 端口，0 字节。当手机在 Recovery 时可读出日志。
- 单独从 Thor 当前槽位只读取得原厂 UEFI。原厂卷中有 UsbfnDwc3Dxe、UsbConfigDxe、UsbInitDxe。v301 的 29 个固件文件中均无这些驱动。原厂 UsbfnDwc3Dxe 的实际 DEPEX 为 15 个协议条件全部成立，含 PlatformInfo；UsbConfigDxe 的 4 个条件中含 ChipInfo 和 PlatformInfo。这两个 GUID 的字节串在 v301 的解压固件卷都未找到。原厂提供者名为 ChipInfo 和 PlatformInfoDxeDriver。静态检查不能替代固件调度、USB 配置控制器枚举、DWC3 专属 DMA 映射与主机收包验证。
- v302 的 PongPower 只从当前 NAS 端点、当前事务和合法的 0x24 数据发布版本、网络注册、CS 与 PS 四个字节。匹配校验不含运营商或用户标识。端点撤销或替换、链路断开、轮询失联时撤销结果。设置在 SIM 状态页单独刷新基带网络状态，保留真实订阅读取。在系统明确无蜂窝能力且订阅读取中断时显示相应原因。原生服务能力未知时保留一次重连。
- Mac 的只读采集器仅在 Recovery 发送器明确尚未取得 fastboot 接口时退避重试；出现传输进度、启动应答不确定或超时则保留原错误。此项覆盖本次采集中实际出现的失败。

## 对照真机与同构建 iPhone 的应用

从手机 OS 区域只读取得系统版本、原装 SIMPasscodeTelephonySettings 插件的 Info.plist 与程序，以及 SIMSetupUIService 的程序与信息。该 PIN 插件是 arm64，含原生 TPSSIMPasscodeUnlockViewController，且和本地系统窗口程序逐字节一致。其控制器有 TPSSubscriberTelephonyController 和订阅上下文相关引用。SIMSetupUIService、InCallService 也在真机系统卷。两处系统应用目录均未找到 MobilePhone.app 或 Phone.app。未操作 SIM 密码。

在同一 22H374 构建的 iPhone11,8 系统中，MobilePhone.app 程序为 6,679,072 字节，lipo 只列出 arm64e。其 111 项直接动态链接路径均可在目标系统卷或目标缓存的镜像列表中找到。目标共享缓存头为 dyld_v1 arm64；新编译的内核 do_cpuid 写入 ARMv8 架构值 0xc，内核的 grade_binary 对该主机子类型接受 arm64 V8 或 ALL。现有 iPhone 原版没有可供该配置加载的程序切片，未安装或注册。原生 PIN 组件已在机上，本次可证实的阻塞点是原生订阅查询。

## 发布记录

首轮发布校验发现新属性名同时出现在内核发布方和内嵌的设置读取方，原有校验要求新增字符串只出现一次。宿主复核为父版本 0、新驱动侧 1、新设置库内 1。发布器新增按版本指定新增字符串精确次数的检查，旧版本的单处要求保留，未调整内核和设置二进制。后续版本需要将此双处标记转入保持相同计数的 witness，或记录明确的变更。

## v302 发布与 RAM 临时启动结果

- 主机基带回归 368 项、设置入口与 UIKit 模拟器、5 组发布回归、2 组只读 loader 校验、8 个 RAM 发送器场景均通过。两组 loader 校验各为 147 块已匹配，待写 0 块。
- 镜像 boot-thor-unixnu-v302-unified.img，96636928 字节，SHA-256 25567ea9eeb9655c8b663331cd952f0cceea57b90ddbdbab1f1474a093ee7299，内核 5E7BEAB2-13C2-3A9C-A58A-A15E099E7655。
- 临时启动前 Recovery 电池 36.4°C，验证目标 thor、槽 a。发送返回 Sending verified boot.img OKAY 和 Booting OKAY，2026-12-05T15:05:41+08:00 已离开 fastboot。此回执只证明 bootloader 接受内存镜像。系统内的 USB 接收器与下一次只读采集已就绪。未发送 SIM PIN、PUK 或拨出号码。
- 本次也重新构建项目已有的 arm64 独立拨号应用，生成 images/v302-unified/ThorDialer.ipa（SHA-256 a6ebf0fd1223806001605fbe728a99455946a60bc9559590a5af9a5486ad85c8）。号码处理测试与签名校验通过。应用将正常号码通过系统 tel: 处理程序交给 InCallService；不提供注册、SIM 密码校验或基带语音后端。本次系统启动镜像没有预装此独立包。启动后的 Mac 开发设备清单仅显示模拟器，无法通过该通道安装至 Thor。
- v302 启动后的 300 秒监听期已结束，Mac 检测到 0 个 Thor CDC 日志端口，未取得系统内 USB 日志。PIN 弹窗、网络注册、设置 watchdog 和系统内温度均待该内核回收日志或用户实测。
