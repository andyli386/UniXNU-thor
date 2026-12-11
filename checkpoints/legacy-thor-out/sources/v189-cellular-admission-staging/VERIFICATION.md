# v189 inherited ICC admission 诊断层验证

本补丁仅位于 v189 staging；源基线是 v188 candidate 的导出源码目录（无 Git 元数据）。未修改 v188 源码、镜像或发布记录，未构建镜像/归档，未执行设备操作。

## 变更与边界

- `ThorModemIccAdmission.h` 保存有来源、完整性、blocker 的有界诊断快照。CMD DB 与 DDR 统计不能赋予 baseline 或 owner。
- active/wake/sleep baseline、owner coverage、baseline source 与 epoch 始终为零；inherited voter 始终未验证，`authAllowed=false`。
- `powerLock` 保护状态与整份快照，日志使用解锁后的副本；描述样本替换旧样本，不累计残缺数据。
- 现有 `modemIccHeld` 从未置 true；AUTH gate 同时要求永久为假的 `authAllowed`。没有新增 ICC RPMh 事务、AUTH 调用或 MMIO 读取。
- 使用现有 `PongProbeRecord(..., PongProbeSkip, ...)`，但基线实现为 no-op shim，不能据此声称有持久 panic 快照。

## 主机验证

```sh
python3 tests/run-host-tests.py
python3 tests/compile-arm64.py
```

- ASan/UBSan：**1805 fail-closed snapshots，PASS**。覆盖完整 plan、full paths + Missing、未知 parser/mask/DDR enum、无效描述、样本替换及稳定 DDR。
- ARM64：`PongPlatformResources.cpp` 单 TU 编译成功（`arm64-apple-ios18.0`）。17 个警告来自未修改的 XNU headers 与 `PongLowDma.h`；没有编译错误。
- 独立审阅：接受。已复核 bit9 incomplete-description blocker 与 `icc_rpmh_tx=not-issued` 的诊断措辞。
- 三个受保护的 v188 源文件与编辑前 `baseline/` 快照逐字节相同：`PongPlatformResources.cpp`、`ThorPas4Kernel.inc`、`README.md`。没有对镜像执行 hash/audit。
- `0001-thor-icc-admission-diagnostics.patch` 已在 staging 的隔离基线副本上通过 `git apply --check`。补丁只含驱动 CPP、header 与驱动 README；测试脚本单独保留于 `tests/`。

完整命令、日志和结构化结果位于 `build/host-test-result.json`、`build/arm64-compile-result.json`、`build/v188-unchanged.json`、`build/verification-summary.json`。主机测试与编译不能证明硬件可用，也不能证明 v188 的桌面冻结已经修复。

## 真正 admission 尚缺

需要权威的 per-BCM/per-voter baseline readback 或明确 owner handoff，覆盖六项 BCM 及 active/wake/sleep；需要可验证的 inherited APSS voter、一致 epoch/串行化、其他 owner contribution 的保留，以及 VCD batch/commit、确认、超时持有与只释放 modem contribution 的协议。CMD DB、18-DRV DDR 统计与复用 TCS 槽内容不能替代这些证据。
