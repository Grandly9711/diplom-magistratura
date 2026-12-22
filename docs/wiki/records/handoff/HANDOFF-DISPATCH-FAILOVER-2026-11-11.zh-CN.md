# 物理切换 OperationStore 至 strogled 的 PostgreSQL 备用

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-FAILOVER-2026-11-11.ru.md) · [English](HANDOFF-DISPATCH-FAILOVER-2026-11-11.en.md) · **简体中文**

</details>

<a id="физическое-переключение-operationstore-на-отставшую-postgresql-standby"></a>

对`2e6c29da45e9b7d476a288fed9377352685444b3`的审计。 执行、核查和自我审查由一名开发者进行。

<a id="сценарий"></a>

## 场景

1. 在单独的Docker电路中，第二座PostgreSQL 18.6被提升。 测试环境通过`pg_verifybackup`测试了物理备份，并等待WAL通过mTLS流动。 要求备案的交易请求被拒绝。
2. 在第一次操作前，运营商停止复制。 原主执行。通过代理创建。 该标记出现在OperationStore中，这是一份在1时代添加Use的外部杂志。 待命的标记不见了 她的WAL落后了
3. 运营商关闭范围，撤销政策负责人。 之前的OperationStore会话结束，新连接被拒绝。 待命助攻队拒绝了两次。 第一次失败是在主机连接时收到的，第二次是在PostgreSQL仍在运行时断开它与网络的连接后收到的。
4. 在停止了之前的容器并检查了其网络连接后，操作员在封闭的范畴上增加了备用状态。 PostgreSQL保留了集群ID，并从时间段1切换到时间段2。 新的主机有一个单独的网络地址和一个TLS密钥。 先前的客户端证书没有通过对新主机的认证。
5. 随着代理和独立的GET的改变，运营商迎来了2时代。 旧要求尚未重新登记。 新的授权请求收到了1个HTTP 201和1个新的UID Deployment。 Dispatch管理局保留了原来的使用，并增加了一个第二位与2序列。

9个物理切换检查和6个逻辑恢复检查都通过，两个测试环境都通过。 第一次物理运行在未完成的SQL跑者请求下停止。 他的脚印被救了。 所有13源头检查已经完成。 通过712输入与Git的验证，Go赛车在绕过166包时记录了2427的PASS测试事件。

工作电路通过读取检查。 楼层保持了3，散列和inode 检查点的序列匹配。 Creative的工作进程保留了1时代和之前的UID可用的Deployment。

运行覆盖了使用单张Docker -demon的可控切换，故意积压WAL和一个独立的Dispatch管理局。 在主机之间切换并恢复Dispatch管理局本身需要单独检查。

<a id="воспроизведение"></a>

## 复现

准备Docker工作配置文件的缓存图像和工具，一个新的结果目录和四个免费的内部子网。

~~~sh
mkdir -p tmp/dispatch-failover-repro/scratch
python3 -I -B conformance/dispatchfailover/check.py \
  --output tmp/dispatch-failover-repro/evidence \
  --scratch tmp/dispatch-failover-repro/scratch \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --source-subnet 172.30.235.0/24 --policy-subnet 172.30.236.0/24 \
  --kind-subnet 172.30.237.0/24 --fence-subnet 172.30.238.0/24
~~~

[假设情况Docker](../../../../conformance/dispatchfailover/check.py) · [物理切换报告](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/physical-report.json) · [日记PostgreSQL](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/postgres-timeline.txt) · [视察摘要](../../../../handoff/DISPATCH-FAILOVER-2026-11-11-evidence/qualification.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-FAILOVER-2026-11-11.md)
