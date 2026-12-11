# v217 图形路径对照

v216 的真实启动参数包含 fb_copy=0、fb_hz=120、pong_gpu_scanout=1 和 pong_metal=1。MiniIOMobileFramebuffer.cpp 的 3018–3033 行在原生 1440×3200 下选择 fThorNativeCpuCopy，同时跳过直接 GPU scanout 的初始化。单独去掉 pong_gpu_scanout 会去掉颜色采样，仍会 CPU 搬屏。v214 成功帧的回收记录有同进程加载的两个签名图库 UUID、GPU 已完成的 fence 和 CPU vector copy 日志；v215 软件对照保留 CPU copy，未采到该签名图形库对或已完成的渲染服务 GPU fence。

在 22H374 同 UUID 的 QuartzCore 中，选项 59 在服务端 Render::LayerHost 构造期间清除传入 flags 的 0x400（rendersAsynchronously）。原来的可见性和 backdrop 分支保留。此前 v206 时钟软件模式的八个已符号化 backboardd 栈有五个出现 CAMetalContextCreate 和活动的 AsynchronousDispatcher。v207 和 v214 的硬件播客样本均未出现同一初始化调用栈。v214 共采到 12 个 backboardd 快照，11 个能看到 dispatcher 线程正在接收运行循环消息。该后验结果只能说明样本取到时的线程状态。

候选 v217 仅在原本会给 backboardd 首次 exec 加载原版硬件 Metal 目录时添加 CA_DISABLE_ASYNCHRONOUS=1。实际证据支持把远程 LayerHost 解码作为独立硬件条件试验。该进程级 QuartzCore 调试选项可能还有其他读取方。候选没有猜测或写入内核 GPU 已完成状态。此开关能否缓解用户可见的定格以及影响多少动画，只能由真机复测。

exec-regression.log 是从候选函数抽取的 ARM64 ASan/UBSan 实行 74 项边界和路径测试。layerhost.log 记录本机匹配的 QuartzCore 指令断言和 262144 组 ARM64 flags 回放。check-route.py 读取实际 Recovery 数据，检查同一 Darwin UUID、原生刷新时基、CPU 复制、两个自定义图形库都在同一 backboardd、该 PID 的已完成 GPU fence、新环境注入和是否回退。该检查通过只代表合成路径选中，不能证明某个特定 LayerHost 收到异步请求。v214 和 v215 真机历史阴性样本见两个 control JSON。实际屏幕层次的完成、返回动画和交互仍需另行核对。
