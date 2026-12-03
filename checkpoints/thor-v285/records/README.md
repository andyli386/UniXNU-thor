# Thor v285 构建记录

2026-12-03 在 Mac mini 完成，小米 12S Ultra，系统 22H374。父镜像 v284 已在真机遇到 CPU 4 内核 panic，用户报告严重发热。详细定位见 [v284-panic.md](v284-panic.md)。

| 项目 | 结果 |
| --- | --- |
| 镜像 | images/v285-unified/boot-thor-unixnu-v285-unified.img |
| 字节数 | 96587776 |
| 镜像 SHA-256 | 6f5c0da3e6e75c2ebbd38723ecf670e9bce57f4f8efe6a0ef6de8c6dc35466d1 |
| 内核 UUID | F066DD48-5ACE-3D35-89AD-C80396AFA939 |
| 内核 SHA-256 | 649cab757529ce7fca1d1b3bc486ddba6c326fafaa15c8ad19c100f9c7f06a79 |
| 主机结果 | 5 组打包测试通过；控制台竞争和 panic 分页回归通过 |
| 手机结果 | 14:53 在 a 槽执行 fastboot boot，Booting OKAY；未刷写启动分区。进入锁屏、交互和运行期温度需另行验证。 |

运行主机回归可使用 `python3.13 -I thor/tests/console-handoff/run.py ../../work/v285-unified/build-tree/.cache/xnu-work`。
