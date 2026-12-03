# v286 真机记录

手机在 v286 桌面热插入一张 SIM，用户观察到状态栏没有信号标记。用户同时确认按电源键亮屏、解锁壁纸动画仍然闪烁。此次没有记录插卡墙钟时间、物理槽号和同步高速录像。

Mac mini 于 2026-12-03 15:45 在临时 recovery 完成只读采集。目录为 work/v286-bringup/capture-20261203-154515。对齐本次内核版本并剔除与前次相同的循环日志尾部，得到本次控制台 4,014,913 字节。恢复环境的电池温度为 40.2 °C，无法据此还原运行时峰值。

## 显示

六次亮屏均等到首帧，四字节显示开关短包均获 DMA 完成。背光从 4 到 314，设定淡入时间 184 ms。六次首次亮度写入都在开屏之后。五次 Mercury 解锁高帧率请求中，有两段在 600 ms 窗口内从 30 Hz 切至 15 Hz。图层清空记录位于熄屏阶段。这些数据不能区分面板亮度瞬变与单缓冲扫描时的像素变化。87 个有触摸的有效间隔中，驱动帧率中位数为 52.7 帧/秒，进程 CPU 时间中位数相当于 2.31 核。驱动帧数与面板实际呈现的完整帧数仍需区分。

## 蜂窝

两逻辑槽在约 379、397、427、457、487、787 秒均为卡错误 3（NO_ATR），1087.5 秒两个逻辑槽均报告无卡。后两次查询间隔五分钟。DMS 明确报告 mode=3（offline），上线请求曾得到 error=52（DeviceNotReady）。已捕获的 NAS Serving System 返回注册状态 0，电路域和分组域的附着状态均为 2。没有同期物理卡槽映射。记录不足以判断哪次查询发生在插卡之后。

v287 订阅 UIM 的 Card Status 与 Slot Status 通知，并在确认通知结构后重新查询逻辑和物理槽。通知合并间隔为一秒，兜底查询为三十秒。只报告物理卡状态、槽激活状态与逻辑槽号。基带注册、信号栏、通话仍需分别验证。

DMS 和 NAS 在本次日志里恰好各出现 10 个答复。DMS 最后一个在约 410 秒，NAS 最后一个在约 493 秒。Linux 对单个目的端口的 QRTR 发送窗口上限也是 10 个包，低水位为 5。后续仍能看到发出的上线请求。检查接收代码发现 QRTR DATA 的 confirm_rx 字段此前未处理。v287 对本地服务消费的、有确认请求的数据包，向原来的远端套接字回送 RESUME_TX。确认排队与应用数据分开，避免 GLINK 暂时忙时丢掉确认。v286 没有记录该标志，故流控是否导致这次真机停止回包要看 v287 的实测回执。[Linux QRTR 收发实现](https://code.googlesource.com/linux/torvalds/linux/+/f24ba334afafc70c3149e9db9c0cf8ecc6d52a09/net/qrtr/af_qrtr.c)

协议参考：[libqmi UIM 服务描述](https://chromium.googlesource.com/chromiumos/third_party/libqmi/+/master/data/qmi-service-uim.json)。

## 传感器、麦克风和通话

AP/SLPI 的目录出现项目 478（32 字节）、479（16384 字节）。尚缺 480、481 和 SMP2P 430，也未记录 SSC 发出的照度、近远、加速度或融合后的重力事件。可按 libssc 的服务发现顺序先查询 light、proximity、accel，单列重力向量验证。[libssc 文档](https://libssc.dylanvanassche.be/docs/)

383.13 秒，音频 DSP 对 APM 准备查询返回 state=2（SpfReady）、status=1。VoiceMemos 约 1244 秒进入前台。当前探针只询问 APM，未采集 PCM。LineageOS 对 thor 的默认手持麦克风使用 CODEC_DMA-LPAIF_RXTX-TX-3，48 kHz、16 位、双声道，走 handset-dmic-endfire。语音识别另有 16 kHz 的 va-mic-asr 路径。后续先用录音取得可回放的 PCM，再结合网络注册分别实测来电、拨出和双向语音。[thor 音频设备选择](https://github.com/LineageOS/android_device_xiaomi_thor/blob/lineage-24.0/audio/resourcemanager_waipio_mtp.xml) · [混音路径](https://github.com/LineageOS/android_device_xiaomi_thor/blob/lineage-24.0/audio/mixer_paths_waipio_mtp.xml)
