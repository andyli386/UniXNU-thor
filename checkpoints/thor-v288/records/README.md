# Thor v288 SIM PIN 与蜂窝设置

v287 真机卡槽 1 曾报告有卡，基带进入 ONLINE，所采 14 个 NAS Serving System 回包均处于搜索态。该版日志只保留卡槽级字段，无法由这些回包判定 PIN1 是否通过。

从 v287 镜像解析出的根节点 compatible 为 J171AP、iPhone17,1、qcom,sm8475，设备树没有 /baseband。对真实系统卷作只读检查，22H374 中两个 CommCenter 作业使用相同的 Label 和可执行文件。蜂窝作业的 _LimitLoadToDeviceTree 为 baseband，非蜂窝作业的 _LimitLoadFromDeviceTree 也为 baseband。系统卷已包含 SIMPasscodeTelephonySettings.bundle，其 NSPrincipalClass 为 TPSSIMPasscodeBundleController。恢复清单中的 J172AP 配套 ICE18 固件，Coachz 上游的参考实现使用 Mav16。

v288 添加真实基带的 /baseband 存在标记，保留显示产品身份。UIM 完整验证卡状态 TLV，按主、副 GW 会话选择 SIM/USIM 应用，按卡内标志读取 PIN1 或通用 PIN 状态。卡槽变更、端点消失和响应过期时清除快照。IODeviceTree:/chosen 的 thor-sim-status-v1 只包含状态与剩余次数。

在设置导航栏点「SIM 状态」查看基带实报值。在基带报告 PIN 或 PUK 锁时，可从诊断窗口打开系统蜂窝设置。只有系统原生界面负责验证密码。该版本没有实现独立的密码发送通道。原生密码提示、密码验证结果、NAS 注册及信号显示需分别用真机确认。新日志前缀为 THOR UIM V288，答复使用同一 UIM 服务的当前事务号。数据中不记录 PIN 或卡号。

来源与复查位置

- QMI UIM 卡状态字段 <https://chromium.googlesource.com/chromiumos/third_party/libqmi/+/master/data/qmi-service-uim.json>
- 移植参考 <https://github.com/UniXNU/QcomBaseband>，所查提交 dd0199cf3300764ed52b23f4a47761f91fab21a2。
- 工作目录 work/v288-bringup，原始对照日志 work/v287-bringup/capture-20261203-164712。

## 构建和临时引导

镜像为 images/v288-unified/boot-thor-unixnu-v288-unified.img，大小 96571392 字节，SHA-256 为 e167e801044a392e52b4c89d21837befaaa17772786552988824e5be9c3f8eb8，内核 UUID 为 7AA43FD9-7E68-3304-ABAD-C25A4D0763DF。发布脚本的 5 组测试全部成功。蜂窝主机测试通过 323 项检查。加载器用系统卷副本验证候选镜像和已装 v287，两次均为 147 个块匹配、0 个待写。2026-12-03 17:29，fastboot 接受临时启动，已装镜像仍为 v287。

项目内新增 userland/thor-dialer。当前系统卷没有 MobilePhone.app，原有 InCallService 为 arm64 并声明处理 tel:。同版本 iPhone XR 恢复包的 MobilePhone 为 arm64e。独立的 arm64 拨号应用使用标准 tel: 交给系统处理，不申请 SIM、麦克风或通讯录权限。独立应用尚未随该镜像预装，实际语音注册、呼出、来电、双向音频需分别验证。

## 首轮真机观察

机主在这次临时启动看到了设置中的「蜂窝」，状态栏只有四个点且无运营商文字，随后界面卡住并手动进入 fastboot。「SIM 状态」面板的结果尚未回报，四个点不能区分等待 PIN、搜网和未附着。

拨号应用的号码处理测试和 arm64 签名校验通过。另行编译的模拟器版本在 iOS 27 启动并显示号码输入框和拨号按钮。该测试未发起呼叫。Mac 上独立包 images/v288-unified/ThorDialer.ipa，SHA-256 为 f6324efd7642efde8bba05fe8ed347e3513b62b2e48ffb96dfce6070836a7350。
