# Thor v281 真机接续记录

目标机为小米 12S Ultra（thor，SM8475），系统为 iPadOS 18.7.10 / 22H374。v281 以 v280 为父镜像。下表的手机日志来自 v279。v281 的构建结果见本目录对应的版本文件，真机结果待回收。

| 顺序 | v279 证据及 v281 改动 | 下一次真机怎么判定 |
| --- | --- | --- |
| 1. 键盘 | 两个应用的 watchdog 栈落在同一组切换键回调。v281 按实际定义方法的类保存原实现，继承和调用 super 两种情况都有主机用例。 | 在备忘录和设置搜索中连续切换中英输入法并输入，复查 watchdog 和主线程栈。 |
| 2. 壁纸 | 378.984 秒时 Mercury 要 80–120 Hz，实际得到 10 Hz。v281 在最近 5 秒有触屏事件且 Mercury 请求至少 80 Hz 时，短时放宽到 30 Hz。静置仍为 2 Hz。单按电源键不会更新触屏时间，因此应单独复测只点亮、不触摸时的闪烁。AegirPoster 在 103.255 秒发生 SIGABRT，属于另一处故障。 | 静态壁纸、Mercury、天文壁纸分别熄屏再点亮。记录闪烁在哪个场景、出现在点亮还是解锁，并对齐壁纸帧率、退出与背光日志。 |
| 3. 亮度 | 唤醒时取消先前渐变，恢复上次请求的亮度。可通过 THOR BACKLIGHT V281 检查面板命令值、返回码、耗时和重试。 | 在低、中、高三档各锁屏再唤醒，比较滑块、肉眼亮度和命令结果。静态壁纸同样闪烁时优先看这一层。 |
| 4. 光感、近距、重力 | Thor 的设备树将传感器 DSP 放在 AP/3。v281 枚举该共享内存分区的 SMP2P 和 GLINK 项。这只能判定传输初始化进度。 | 查 THOR SENSOR V281，然后确认 SLPI 启动、SSC 服务 400、实际发布的 SUID。分别验遮光和照亮的 lux 变化、遮挡移开的 NEAR/FAR、平放和翻转时的三轴与时间戳，再接系统亮度和旋转。若使用 SSC 重力融合，单独验其 gravity 数据。 |
| 5. 双卡、数据 | 65.15 秒两次拒收 ruleset。UIM 能回答但两槽均 fault。79.78 秒请求在线返回错误 52。v281 保留 v280 的子目录修复，校正周期统计的时间单位。 | 按文件请求、完成、超时／重传、DMS 模式、UIM 各槽状态、NAS 注册和数据承载逐级核实。即使收到 mcfg 请求也必须确认传输完成，不能凭 ruleset 写入推断入网。 |
| 6. 麦克风、通话 | 70.40 秒基带公布 VOICE（服务 9）和 UIM（服务 11）。80.39 秒 adsp_apps 打开。v281 在已有边上发只读 AudioReach APM 就绪查询，按端口及 token 对应回答。 | 先看 THOR AUDIO V281 的回复或超时。随后才能接录音图，检查实际 PCM 的时长、音量和左右通道，再经系统录音入口回放。呼入、呼出、听筒、免提、近耳熄屏和双向语音分别验收。 |

## 公开实现与本机差异

- Xiaomi 12S（mayfly）的 XNU 项目已有 DCS 0x51 亮度和三级 TDM 扬声器通路。该机面板和功放配置只作结构参考。[HakiOS mayfly](https://github.com/cotunjr/hakios-mayfly)
- Nothing Phone (2) 的 UniXNU 移植记录了真实 SIM、网络注册和蜂窝数据。项目把原生语音和麦克风 PCM 单列为待验证项。[UniXNU Pong](https://unixnu.com/devices/pong)
- 同 SoC 的 diting 在 Linux 上已测得实际光感和加速度、重力服务、遮挡切换，以及 3G 双向语音。其传感器注册文件的时间戳和设备坐标系均影响结果。VoLTE 仍列为后续工作。[diting 测试记录](https://github.com/royka1/diting-ubuntu/blob/main/docs/BRINGUP_STATUS.md)
- Thor 的 LineageOS 音频配置给出手机麦克风默认 TX-3、48 kHz、16 位、双通道，免提麦克风默认同后端单通道。原机 vendor 的 sku_cape 混音器叠加文件中 handset-dmic-endfire 确实连接 AMIC1 和 AMIC5。听筒和扬声器在该机型 LineageOS 配置里走 TDM-LPAIF-RX-TERTIARY-VIRT-0。恢复环境同时带有多个 SKU，实际选择仍须工作系统验证。[Thor 音频配置](https://github.com/LineageOS/android_device_xiaomi_thor/tree/lineage-23.2/audio)

## 主机结果

候选镜像 boot-thor-unixnu-v281-unified.img 共 96,555,008 字节，SHA-256 为 c3ae615a526642911ac9ae8b0ef5de6d56b7ea00edca37fd0927babf46f53fec。内核 UUID 为 76BDCD3F-02B5-39B7-BF5D-1829FA9588DD。打包记录中的五组用户态测试均返回 0，另有 234 项蜂窝文件服务检查通过。用同一份克隆系统卷验证 v281 和 v279 两个 boot_a 输入，加载器均识别到全部 147 个块已经是目标内容，写入数为 0。这给保留 v279 的临时启动提供了主机依据。
