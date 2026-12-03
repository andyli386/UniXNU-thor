# v285 真机记录与 v286 修改依据

设备为小米 12S Ultra（thor），系统 22H374。2026-12-03 15:04 从临时 recovery 只读采集。目录为 `work/v285-bringup/capture-20261203-150416`。按内核构建标识匹配原始镜像，从持久化内核日志末尾剔除与上次快照相同的 2,981,919 字节。新日志覆盖至开机后 593.26 秒，首帧控制台交接成功，本次没有新的有效 panic 槽记录。

## 亮屏与地球键

| 第几次亮屏 | 首次亮度写入（毫秒） | 到达目标亮度（毫秒） | 恢复调光（毫秒） |
| --- | ---: | ---: | ---: |
| 1 | 0.277 | 191.792 | 192.046 |
| 2 | 0.228 | 191.923 | 192.237 |
| 3 | 0.306 | 181.317 | 181.569 |

三次均由首帧触发，软件背光均从 4 淡入至 856。v285 的显示开关指令把 0x28/0x29 放在 8 字节缓冲区的第 5 字节，而短包类型 0x05 从包头读取命令。v286 单独修正为四字节 `28 00 05 80` 和 `29 00 05 80`，保留原有首帧等待与淡入时序。根据控制器回执记录请求的命令、DMA 长度和结果。[Linux MSM DSI 打包](https://codebrowser.dev/linux/linux/drivers/gpu/drm/msm/dsi/dsi_host.c.html#1314) · [MIPI DSI 短包定义](https://codebrowser.dev/linux/linux/drivers/gpu/drm/drm_mipi_dsi.c.html#574)

用户确认 v285 可以切换键盘。同次内核日志包含 31 条原生动作记录，多个记录可属于同一次轻点。v286 将常用 480 × 301 点键盘上的修复按钮从 (16,253) 移到 (16,247)，保留 44 × 44 点触区、UIKit 点击处理和其他键位。

## 掉帧与温度

面板计数测得 119.5 Hz。121 个有触摸且间隔合格的采样窗口中，驱动帧率中位数 41.8 fps。在有时间戳且完整的交互统计中，1457 个提交间隔有 1318 个超过 8.33 毫秒；写入方等待超预算 742 次，最终绘制阶段超预算 0 次。各阶段可能在同一帧超时。18 个无触摸、软件刷新的相邻统计区间中，入队和写回的中位速率均约为 10 次/秒。这些数据分别表示硬件刷新、提交、写回和 CPU 时间，没有逐帧光学测量。

进入 recovery 时电池为 38.5 °C，cpu_therm 为 44.07 °C。iOS 正常使用期间的温度峰值未知。

## 传感器、蜂窝与音频

| 通路 | 新日志及本机板级配置 | 尚缺的实测 |
| --- | --- | --- |
| 环境光 | 两次读取 AP/SLPI 共享目录均得到 478 项 32 字节、479 项 16384 字节；480、481 无条目。recovery 读取时 SLPI offline。 | iOS 侧 SSC 的环境光标识和带时间戳的 lux，之后才能驱动自动亮度。 |
| 重力及方向 | 板级配置清单包含 BMI26x、LSM6DSO。当前实例尚未辨识。 | 枚举加速度或融合重力的标识，翻面时相应轴反号并保持时间连续。 |
| 距离 | Thor 设备资料列出超声近距，本机混音器同时有 ultrasound-handset 与 ultrasound-mic。 | 运行期选路、靠近和离开两个事件，以及通话近耳熄屏。 |
| 蜂窝与 SIM | 约 95.9 秒基带公布 VOICE 9、UIM 11。DMS 返回离线 3，切在线返回 52。卡状态返回两逻辑槽均为 2/3（未收到 ATR）。NAS 查询成功，服务系统 TLV 的注册字段为 0、CS 和 PS 附着字段均为 2。 | 物理槽映射、卡复位应答、基带在线、网络注册和数据承载。 |
| 通话与麦克风 | 105.89 秒 ADSP 回应 APM token=1、state=2、status=1。本机 sku_cape 配置中的默认手持输入为 CODEC_DMA-LPAIF_RXTX-TX-3、48 kHz、16 位双通道，免提默认同后端单通道。 | 首先取得实际录音 PCM 并回放；通话还需注册、呼入呼出及听筒和免提的双向音频。 |

[Thor 机型清单](https://github.com/LineageOS/lineage_wiki/blob/main/_data/devices/thor.yml) · [卡槽错误枚举](https://freedesktop.org/software/libqmi/libqmi-glib/latest/enum.UimCardError.html) · [调制解调器错误枚举](https://freedesktop.org/software/libqmi/libqmi-glib/latest/error.ProtocolError.html)

15:21 又从同一台手机的 recovery 读取运行时设备树，落盘 911204 字节。L1 面板的 WQHD 60 Hz 和 120 Hz 两套命令都使用 0x05 短包，命令及填充分别为 29 00 和 28 00。SLPI 节点为 qcom,waipio-slpi-pas，共享内存对端 PID 3，SMP2P 项为 481 和 430。保留内存起点 0x88000000、长度 0x01900000，与仓库 dts/pong.dts 的 no-map 区一致。板级音频节点同时列出 WCD938x codec 及其 SoundWire TX/RX 从设备。以上均为静态接线证据。此时电池为 35.9 °C。

同版原始输入保存在 Mac mini 的采集目录及 `work/v281-bringup/{mixer_paths_waipio_mtp.xml,resourcemanager_waipio_mtp.xml,proprietary-files.txt}`。
