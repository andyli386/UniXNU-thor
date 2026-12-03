# Thor v286 真机试用镜像

2026-12-03，Xiaomi 12S Ultra，22H374。修正 L1 面板的 DCS 熄屏与亮屏短包格式，并把竖屏键盘的地球键上移最多 6 个点。完整采集、掉帧统计及外设情况见 [v285 真机记录](v285-device.md)。

| 项目 | 结果 |
| --- | --- |
| 镜像 | images/v286-unified/boot-thor-unixnu-v286-unified.img |
| 大小 | 96587776 字节 |
| SHA-256 | 038b3d6e1ce72b9ce63aab43f5c857ac7aaa7137b0daa69041ad8befde406a70 |
| 内核 UUID | 4CA66B11-9760-39CE-9F70-B137761FF63F |
| 内核 SHA-256 | cdd59eb940a993ece2752278e6c8f7f35eee6f5ab410083e13e6e6e19cb7e885 |
| 回归 | 打包内 5 组通过。额外验证背光状态及四字节短包、地球键 44 点触区及边缘裁剪、控制台交接、237 项蜂窝测试。 |
| 加载器 | 对候选镜像和 a 槽已装 v279，在系统卷副本上均得到 147 项已匹配、0 项需写入。 |
| 真机 | 2026-12-03T15:26:14.765800+08:00 从 fastboot 临时引导，产品 thor，当前槽 a，引导器返回 OKAY。视觉效果、发热和外设端到端可用性须真机单独确认。 |

真机回执和采集记录在 work/v286-bringup，构建校验在 images/v286-unified/unified-verification.json。此轮手机上执行 fastboot boot，未执行分区刷写。
