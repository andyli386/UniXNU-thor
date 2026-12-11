# Thor v187 PAS4 加载、复位和运行期的证据

原始输入来自这台 Thor 的 FDT（CRC 0xc141accf），以及项目保存的 MiCode mayfly-s-oss Cape 驱动。v187 以 v186 成功收到 AOP load_state 回执为起点。v187 启动前没有该版本的真实 PAS 返回码和基带 READY 观测。

## 原厂的调用顺序

1. qcom_q6v5_pas.c 第 275 至 293 行先尝试 crypto_ddr，再以 qcom_mdt_load_no_free 加载。scm_pas_enable_bw 的返回值在此未作判决。PAS_INIT_IMAGE 提交含原厂证书/哈希表的元数据，PAS_MEM_SETUP 设置可重定位的 MPSS 内存范围，随后将段写入保留区。
2. 同文件第 351 至 394 行从 qcom_q6v5_prepare 开始，启用看门狗、fatal、handover、ready 等事件的接收状态。驱动申请 rproc_ddr 带宽票，若已获取的总线 client 提交失败则回退。驱动再处理配置的电源域、AOP load_state、XO 与板级 regulators；原厂在 cmd5 前还尝试 crypto_ddr，未以该调用的返回值作为中止条件。源码中 bus_client 缺失的降级路径仅打印错误。本机 FDT 明确定义 rproc_ddr 和 crypto_ddr。
3. FDT 的 remoteproc-mss@04080000 定义 XO，定义 cx 与 mx 的电压等级 384 和负载 100000。板上 mx 指向 VDD_MODEM_LEVEL。Cape 的静态 descriptor 使用 PAS 4、无 aggre2、无额外 active/proxy 电源域数组。FDT 为 rproc_ddr 配置 EBI/LLCC 的 HLOS 路径。v187 的 ARC 确认覆盖本机 CX、MSS、XO。
4. 驱动接着提交 qcom_scm_pas_auth_and_reset(4)，SMC 标识 0x42000205，只有 PAS ID 一个参数。原厂随后等 READY，通常限时 5000 ms，并有远端故障和超时的回退处理。后续 GLINK 通道 IPCRTR 承载 QRTR，RMTFS 是基带运行期间的主机服务。原厂在 cmd5 前没有检查 RMTFS 或 QRTR 是否在线。

## 两个尚未接手的资源

原厂 drivers/interconnect/qcom/waipio.c 的 bcm_acv 和 bcm_mc0 均属于 HLOS voter 0。核对 stock CMD DB 的 ACV 行为地址 0x50058、unit 1、width 1、VCD 11；MC0 为 0x50000、unit 3200000、width 16、VCD 0。请求 avg=0、peak=UINT_MAX。ACV 占用可叠加的 enable/performance 位，MC0 另有 average 和 peak。只写 modem 的命令会覆盖同一 APSS 票的已有成分。

PongPower/ThorModemIcc.h 与 PongPlatformResources.cpp 的 ICC 例程能从 CMD DB 验证这些资源并产生 modem 请求字，但当前记录的是 tx=deferred-no-inherited-baseline。stock bcm-voter.c 第 70 至 126 行先聚合所有已登记的本机软件消费者，再经 rpmh_write_batch 提交，keepalive 只在完整 provider 生命周期中处理。其写入前未读取硬件保存的同一 HLOS 聚合票。rpmh-rsc.c 所示 TCS CMD_DATA 属可复用的命令槽，只能解释当前/最近一条提交。soc_sleep_stats.c 中 drvs_ddr_votes 提供 18 个 DRV 的 DDR 统计，缺少按 BCM、APSS voter、active/wake/sleep 桶区分的 ACV/MC0 票。没有在已核对的本机 XNU/原厂路径中找到能回读并还原这两项继承票的接口。下一步应核实继续使用同一 APSS voter 的 HLOS 子消费方，使用一致的按桶聚合与所有者交接，以便正常 READY 后以及失败时释放本次新增的票。直接用调制解调器需求覆盖继承票会丢失原有 average 或使能位。

## 本版本可见的分界

v187 在 AOP、新 ARC 回执、冷态、保留区与 GIC 实读确认后，实际提交 cmd1 与 cmd2；每个成功结果均要求 x0 与 x1 为零。文件/零段只在两个结果都成功后写入。WAITQ SLEEP 与 EBUSY 在共享 GPU SCM 门锁外处理，A6 续调在单次有界持锁期间执行，超时保留等待 token。达到 segments-loaded-owned 后，本次提交的开发范围在 AUTH_AND_RESET 前停止，以便继续交接 rproc_ddr 与完成运行期 READY/错误/停机事件的处理。此划分不以 RMTFS 是否在线作为安全调用前置条件。

v186 最终内核执行区包含 _armcpu_spi_attach 0xfffffff00a26c52c，_pong_thor_modem_load_firmware 0xfffffff00a272418，_pong_scm_call_lock 0xfffffff00a29f950。v187 单编 ARM64 对象引用前两项为 weak_import，目的是兼容其他未带对应驱动的板形；最终 v187 内核的地址/弱引用绑定需要由集成构建另外验收。ASan/UBSan 协议测试、v186 私有头构建 v187 ARM64 对象已完成。

## 本机索引

- /tmp/thor.dts 的固件 SCM 节点、自 10841 行的 Cape modem PAS 节点和 GICv3 distributor 节点
- thor-out/v185-modem-staging/qcom_q6v5_pas.c、rpmh-rsc.c、soc_sleep_stats.c
- thor-out/v184-modem-staging/waipio.c、bcm-voter.c、stock-bcm-rows.actual
- thor-out/v187-pas-staging/qcom_scm.c、qcom_scm-smc.c、bcm-audit.txt、check-arm.sh、PongPlatformResources.o、test-pas4
