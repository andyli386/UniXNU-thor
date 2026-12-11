# v207 播客的 Metal/Turnip 栈和工作量

第二份前台切换栈的 T1021 经过 NBEncoder::endEncoding、RenderLowering::end_pass 和 inline_splits::record_kept。真实 v207 Turnip 的 0x56cc4 是 tu_cmd_render<chip7> 的普通存储指令；上层 0xb4f304 返回到上一段 Vulkan render pass 的结束调用，之后才会走这一段的录制循环。T1039 在另一线程的真实 fence 上等待。采样点无法测量一次调用的持续时间，也不能替代失去进度后的终末栈。

ended encoder 消费原句柄；本线程的 FFI guard 捕获 unwind 并记录线程本地错误。审阅已发布分支的 slot.drain、end_pass 和 completion 后，没有在该样本调用链找到持有回调需要的锁再等待回调的证据。planned、take_while、skip(inlined) 及每组 draw 序列限制已录制段的重复执行；KeptRoom 在 pass 结束时归还。按所有 instance 遍历 tile dispatch 的另一处确有 P×D 条件判断，v207 ObjC 前端拒绝相应的显式 tile dispatch 调用。

找到一个可独立复现的二次成本。pass_shadows 按 Arc 分配身份去重，每来一个新对象都会从头扫描已遇到的全部对象。全异 64、128、256 个输入时分别比较 2,016、8,128、32,640 次；相同输入分别比较 63、127、255 次。这个收集阶段在样本 PC 之后，现场日志没有这次 pass 的唯一 shadow 数。真实应用画面冻结、GPU fence 的最终返回以及该路径对帧时间的贡献仍待现场证据区分。

podcasts-record-kept.asm、podcasts-turnip-pc.asm 给出实物指令。check-pass-shadow-work.py 与 pass-shadow-work.txt 给出精确源函数的计数回归。
