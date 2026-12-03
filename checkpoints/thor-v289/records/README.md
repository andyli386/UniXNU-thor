# Thor v289 蜂窝会话

v288 的 8 次 UIM 卡状态都显示卡槽 1 已检测到 USIM、GW 会话缺失、PIN 状态未初始化。14 次 NAS 查询仍在搜索。Preferences 在一次场景更新中超过 60 秒，被 watchdog 终止。CommCenter、Preferences 和多种系统服务收到 CPU 唤醒告警。基带的状态轮询不能解释这些进程的全部唤醒。

v289 在同一轮卡状态与物理卡槽应答都有效、基带已在线时，用所选 USIM 自报的 AID 请求 UIM Change Provisioning Session（0x0038）。原有主、副会话保留。使用已有的 PIN 状态属性，激活应答后重新查卡。已锁、应用不明确、映射冲突、缺少 AID 等情况会跳过。重试限额为每次连续在卡三次，间隔至少 30 秒。AID 仅用于发送给基带。卡状态属性和事件记录均不包含 AID 或 PIN。

保活期间，链路启动和有流量时沿用原轮询间隔。启动满 25 秒、基带在线且连续安静超过 2 秒后，若没有积压数据或待发确认，轮询间隔放宽至 50 毫秒。

主机蜂窝回归验证通过 339 项。真机依据为相同启动中的 THOR UIM V289 激活与应答、THOR UIM V288 后续卡状态和 NAS 0x24 注册结果。设置卡死和发热另看 watchdog、CPU 唤醒和负载。拨号及语音尚需分别验证。

协议参考 [libqmi UIM 消息定义](https://github.com/linux-mobile-broadband/libqmi/blob/main/data/qmi-service-uim.json)。
