# Thor v205 软件合成真机核对

两个镜像共用一个 Darwin 内核和一套诊断库。两个菜单都默认倒计时进入 XNU，使用 v203 B 的原生工作区、120 Hz 设置和 CPU 写屏。核对两次运行时，使用 verified-pair.json 的镜像哈希，并按 boot UUID 区分日志。

| 镜像 | GPU 初始化 | 预期回执 |
| --- | --- | --- |
| boot-thor-unixnu-v205-software-private-gpu.img | 内核保留真实 CP 和父电源 owner | 先出现 Thor shared parent ARC votes acknowledged，再出现 THOR GPU V205: healthy kernel backend。前台应用和 backboardd 均不发布 raw/Metal/scanout 用户通道。 |
| boot-thor-unixnu-v205-software-gpu-off.img | 不请求 Adreno 启动 | 无 CP 启动和私有 GPU 回执。共享 CX 继承基线若未知，蜂窝 ARC 会较早停在 baseline-unknown。 |

两次都应出现 THOR UI V205 的软件合成选择。面板扫描值、每个窗口的实际写屏数和是否定格要分别看。把进入桌面、打开第一个应用、再打开第二个应用时的前后台事件，连同线程栈、written 序号、面板计数和单调时钟放在同一 boot 的时间线上。若没有第二个应用事件，就将复现时间记为未确定。

私有 GPU 只在真实 CP 自检完成后留下设备状态；在向 IOKit 注册 raw 或 Metal 服务前返回。软件模式在 gop scanout 分配前返回。backboardd 的桥目录 staging 也在文件发布前返回。进入基带阶段需核对 ARC 的实际 ACK、AOSS 消费回执、PAS4 的命令返回以及远端 READY。

tests/test-policy.py 重放生产代码 192 种板型、参数、健康和发布结果。package-v205.py verify private 及 verify control 对发布字节复验。prepare/audit-pair.py 直接解析 Android v4 与两份 FAT16，将两个菜单逐字节对回 v203 B，同时核对内核和嵌入组件。
