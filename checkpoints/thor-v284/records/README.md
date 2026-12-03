# Thor v284 真机试用记录

小米 12S Ultra（thor），22H374。父镜像为 v283。构建与日志均在 Mac mini。

| 路径 | v283 真机记录 | v284 变化 |
| --- | --- | --- |
| 唤醒背光 | 两次从 4 渐亮到 856。开始后约 125 ms 恢复硬件调光，渐亮约 185 ms 才结束。 | 正常写入目标后恢复，保留 120 ms 的最小间隔。失败有定时回退，熄屏取消旧请求。 |
| 地球键 | 键可见，29 次将按钮恢复到可见位置。用户需更改英文布局才调出中文。 | 空的按钮点击区域随原生控件恢复。可见按钮内的点击落空或只命中容器时，交还原生按钮。分别记录命中、抬手和原生点击回调。 |
| 亮屏发热和掉帧 | 未标记触摸的 247 个约一秒样本，驱动计帧中位数 11，累计 CPU 时间中位数 324 ms，写回使用 4 个线程。 | 连续 3 个 60–180 ms 的单层原生画面提交且至少 1.2 秒无触摸时，单线程写回。一次超过 8 ms，恢复并行至少 5 秒。每次提交均完成写回。 |

### 静置时谁在提交画面

复查 v283 的 6200–7500 秒。取相邻约 10 秒、有相同触摸时间戳的 128 对扫描记录，入队、写回、原生底层绘制的增量中位数均为 9.985 次/秒，跳过为 0。入队计数器只在调用者为 backboardd 且有底层表面时递增。静置的提交已经从 backboardd 进入驱动。每次 1440×3200 的 32 位全屏绘制对应 18,432,000 字节的像素写入，按上述频率推算约 184 MB/s。该数值未使用内存总线计数器，不能换算成温度或功耗。v284 可以检验减少并行写回线程的效果；进一步降低写入量需要辨别上层提交的内容变化。

## 构建与硬件状态

- 镜像为 `images/v284-unified/boot-thor-unixnu-v284-unified.img`，96,571,392 字节。SHA-256 `7efbff68158ee043cd8236e628f597fb26f120a6a0abedb84d51e8f421c6ec8e`。
- 内核 UUID `0405D768-BA7C-32FD-80BE-4A83B7D9B479`，SHA-256 `364ea763fdbedb2965900f139d4d1494f94d3108218e6a608b39eafdf545f16c`。
- 打包内的 5 组测试通过。另行通过背光时序测试和 237 项蜂窝回归。加载器在系统卷副本上分别检查 v284 与 a 槽 v279 的记录，两次均为 147 项已匹配、0 项需写入。
- 临时引导时间 2026-12-03T12:54:52.228365+08:00，引导器返回 OKAY。锁屏画面、输入切换、掉帧与机身温度需要该版独立的真机证据。
- 试用前 12:47 在 recovery 内取了一次温度，电池为 36.3 °C、`cpu_therm` 为 41.26 °C、GPU 两区为 44.6/44.2 °C。USB 供电，电池处于充电状态。这组数据用于比对退出 iOS 后的采样。上版 iOS 运行期缺少温度读数。
- 上版已收到 UIM 查询回复，双槽均为 state=2、card_error=3。话音、麦克风和 SLPI 光线、距离、加速度样本仍缺少端到端验证。

## 后续硬件移植依据

v283 的真实回包为 APM token=1、SPF state=2、status=1，与项目中 SpfIsReady 匹配。音频 DSP 已能应答，下一步需分别验证模拟麦克风路由、录音图和有变化的 PCM 输入。LineageOS 的 thor 分支将 handset-mic 指向 amic1、speaker-mic 指向 amic5，handset-mic-unprocessed 使用 dmic2。设备专用清单同时列出 BMI26x、LSM6DSO、TCS3408、TMD3719 配置，具体装配需要运行期枚举确认。

- [thor 麦克风路由](https://github.com/LineageOS/android_device_xiaomi_thor/blob/913b810194be74cb7355206a348f0099e3934b47/audio/mixer_paths_waipio_mtp.xml#L2189)
- [thor 传感器配置清单](https://github.com/LineageOS/android_device_xiaomi_thor/blob/913b810194be74cb7355206a348f0099e3934b47/proprietary-files.txt)

原始主机记录在 `work/v284-bringup`。临时引导回执为 `device/fastboot-boot.log`，温度记录为 `thermal-baseline.txt`，回到 fastboot 或 recovery 后的快照在 `capture-*`。
