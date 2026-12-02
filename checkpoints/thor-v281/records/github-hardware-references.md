# Thor v281 后续移植参考 · 2026-12-02

以下比较以 Mac mini 的 v281 源码、打包记录、Thor 原厂恢复设备树和 v279 真机日志为基准。每项中其他机型的结果均注明来源。

## 1. 面板刷新和壁纸

独立的 12S Ultra 移植 Yu-DaTouX/hakios-thor 在 iOS 16.5 上实测，DPU 每 60 个 TE 才送一帧时，1.3 秒帧计数只增加 1；改为每个 TE 都送一帧，1.319 秒增加 80。可借鉴它分别测硬件刷新与软件渲染的方法。[同机型显示记录](https://github.com/Yu-DaTouX/hakios-thor/blob/af36baf2efd62c65e7ccdd6937ff0955c2318b97/docs/display-refresh.md)

v279 已为 0x80000001，即每个 TE 送一帧。解锁壁纸请求 80–120 Hz 之后，THOR SCANOUT V187 在 379.095395 和 380.098078 秒的采样显示：面板帧计数 33707 → 33829，swap 序号 5666 → 5708，写入序号 5661 → 5703。序号差无法证明实际独立画面数。v279 日志确认原生分辨率使用 CPU 拷贝；v281 的 fb_copy=0 与 pong_gpu_scanout=1 同时出现，原生 CPU 分支会跳过直接扫描输出。下一步在同一滑动或解锁操作中分开看 GPU 完成、提交、写回与显示切换的间隔，统计超过 8.33 ms 的频次。

小米 17 Pro 的 0217 补丁分别持有屏幕正在读取和已经排队的 IOSurface，在硬件确认切换之后释放旧缓冲。先评估 Thor 的缓冲区格式、映射和生命周期，再以现有 CPU 拷贝为对照。静态壁纸、Mercury 触摸解锁、单按电源键、天文壁纸应分别测量。[Pandora 扫描输出补丁](https://github.com/ShueiTsuki/data-a-live/blob/d2c7089b0a2e/xnu/patches/0217-pandora-scanout.patch)

## 2. 唤醒亮度

Thor 面板 L1 38 0c 0a 的设备树同时配置首帧后更新背光和 120 ms 的调光延迟。厂商驱动在亮度从零恢复或恢复调光等条件下按状态执行。0x51 设置亮度，0x53 切换调光。普通 Android 发送函数低字节先组包，设备驱动先交换字节，线上顺序与 v281 的高字节先一致。v281 已等待首帧或超时后开屏并重发 0x51，源码沿用初始化留下的 0x53 状态。优先在低亮度静态壁纸上对齐首帧、点亮、首次背光、调光恢复与闪动时刻。120 ms 只对应调光动作。[Thor 面板参数](https://github.com/LineageOS/android_kernel_xiaomi_sm8450-devicetrees/blob/c9b7710c736ecc5f6bc444f73c4b3885e0c4a9a3/qcom/display/display/dsi-panel-l1-38-0c-0a-dsc-cmd.dtsi) · [调光命令](https://github.com/LineageOS/android_kernel_xiaomi_sm8450-devicetrees/blob/c9b7710c736ecc5f6bc444f73c4b3885e0c4a9a3/qcom/display/display/dsi-panel-l1-38-0c-0a-dsc-cmd-common.dtsi) · [厂商实现](https://github.com/LineageOS/android_kernel_xiaomi_sm8450-modules/blob/3b30ba7df6608c97c0ba2d55d679a6b5987c4c66/qcom/opensource/display-drivers/msm/mi_disp/mi_dsi_panel.c)

## 3. 双卡与蜂窝数据

libqmi 定义错误 52 为 DeviceNotReady。UIM Get Card Status 的每个卡槽条目都含 Error code。v281 的 ThorUimStatus::cards 检查卡状态、应用数和长度，跳过了第 5 字节的逐卡错误类型。优先保留槽序号、状态与错误枚举，以区分断电、轮询失败、未收到 ATR、电压不匹配等情况。在服务支持时，用只读 Get Slot Status（0x0047）核对物理槽与逻辑槽。随后把 TFTP 文件完成、DMS 在线和 NAS 注册排成时间线。现有日志只证明设备未就绪及两槽故障。[QMI 错误码](https://github.com/linux-mobile-broadband/libqmi/blob/1cad48593c8335b9b18992f97bf5320b110a112a/src/libqmi-glib/qmi-errors.h) · [UIM 布局](https://github.com/linux-mobile-broadband/libqmi/blob/1cad48593c8335b9b18992f97bf5320b110a112a/data/qmi-service-uim.json)

待本机 UIM、DMS、NAS 成立，可参考 Coachz 把 QRTR/QMUX 接到 AppleBaseband 的异步收发及数据端口。Coachz 在 SC7180/iOS 17 上有真实 SIM 和 LTE 数据实测；IPA v4.2 和板级参数属于 Coachz。[QcomBaseband](https://github.com/UniXNU/QcomBaseband)

## 4. 光感、近距、重力

diting 的 Linux 实现用 hexagonrpcd 提供传感器配置和可写注册表，再通过 SSC 的 QMI 服务 400 枚举可用传感器。项目记录过配置时间戳变化引发重新解析和 DSP 崩溃。Thor v281 检查了共享内存边，后续依次验证 SLPI 启动、配置访问、服务 400、传感器 SUID 及带时间戳的样本，再接系统接口。分别验明暗 lux、翻面时重力轴和方向，以及靠近和移开时的事件。[hexagonrpc](https://github.com/linux-msm/hexagonrpc/tree/da7a3742ab8d5273a281b70ee11f16fb2cb6a690) · [diting 传感器实测](https://github.com/royka1/diting-ubuntu/blob/c68ff47db947/docs/BRINGUP_STATUS.md)

LineageOS 将 Thor 的距离感应标为超声近距。Thor 的公开混音器与本地原厂 sku_cape 叠加文件都包含 ultrasound-handset 和 ultrasound-mic。先看 SSC 有没有 proximity 及遮挡翻转，再判断是否需要打通超声收发或虚拟近距服务。仅凭混音器配置无法确定当前生效的路由。[Thor 机型说明](https://github.com/LineageOS/lineage_wiki/blob/main/_data/devices/thor.yml) · [Thor 混音器](https://github.com/LineageOS/android_device_xiaomi_thor/blob/c5582fe52226/audio/mixer_paths_waipio_mtp.xml)

## 5. 麦克风与通话

diting 的 voice-tplg.py 提供从设备 ACDB 描述生成语音图的参考。diting-voice-pcm 在通话期间维持 DSP 收、发两条 hostless 路径，modem、VCPM 和 codec 在 DSP 内传输语音。实测为 3G 双向通话，VoLTE 的 IMS 链路须另验。apollo 的旧 HakiOS 真机用 Voice Memos 录到了两个麦克风，可借用系统端验收方式。Thor 先等 v281 的 APM 回复，接本机 TX-3 录音图，用讲话／静音检查电平、通道和回放，再分别验听筒及免提通话。[语音图生成](https://github.com/royka1/diting-ubuntu/blob/c68ff47db947/tools/acdb/voice-tplg.py) · [通话双向路由](https://github.com/royka1/diting-ubuntu/blob/c68ff47db947/ubuntu-diting/packages/device-xiaomi-diting/src/diting-voice-pcm) · [apollo 录音记录](https://github.com/Pistachio-Project/UniXNU-apollo/blob/a7efc0c292d3/porting.toml)
