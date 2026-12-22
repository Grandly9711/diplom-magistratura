# 以 回滚 创建 Dispatch 权限

<details>
<summary>其他语言</summary>

[Русский](HANDOFF-DISPATCH-ANCHOR-2026-11-11.ru.md) · [English](HANDOFF-DISPATCH-ANCHOR-2026-11-11.en.md) · **简体中文**

</details>

<a id="блокировка-create-при-откате-dispatch-authority"></a>

对`08f867eb5389cb717accdd9ff0c16b014f177b0f`的审计。 实施和自我审查由一个开发商进行。

`aprime-dispatch-proxy/v2`配置文件将范围绑定在一个独立的PostgreSQL锚上。 在范围锁下，日记构成初步用途和两个检查站。 代理确认COMMIT主播到COMMIT杂志。 然后检查POST 之前的当前权限。 如果出现不匹配，锚会修复`journal_mismatch`，日志交易会回滚。 当地消费OperationStore另行计提。

003移位将原`burn`撤销代理。 一旦捆绑起来，地方地位改变和恢复时代就会遭到拒绝。 运营商停机范围由独立的锚定。 对于v1和v2，分别使用严格的配置方案。 [概况和边界编制](../../../../sql/dispatchanchor/README.zh-CN.md)

<a id="проверка-на-docker-стенде"></a>

## 检查Docker - 测试环境

1. 四个独立的PostgreSQL s服务于OperationStore，政策负责人，Dispatch权威和主播。 使用了PostgreSQL 18.6，类型和个人的mTLS LOGIN。 没有主播的v2配置已被否决。
2. 两项不同的核准请求分别收到1项HTTP 201和2项不同的UID Deployment。 主播已到达3修订。 在登记第二次请求之后，在装运之间清除日志的备份。
3. 后援以基地前名重建。 地址TLS，UUID，LOGIN和开放时代的1保存完好。 第一个使用被留在杂志上。 新获批准的请求被拒绝，直到POST。 主播保留了3修订版，`journal_mismatch`的历史和原因。
4. 在OperationStore恢复后，原请求也被驳回。 本期日记归还后，又拒绝了另一项新要求。 在所有三次当地消费尝试中，审计中的Creat数仍为2次，Option返回HTTP 404。

六个 v2 支票和6张 v1 回归检查已经过去，两个 测试环境 清除。 第一稿运行停止等待英语消息CLI。 第二种发现一个索引类型，严格解码器拒绝了。 这两起案件都得到了纠正，节省了费用。 通过13源检查和Go赛事，与2433 PASS测试事件没有FAIL。 718输入用Git进行验证。

正在工作的Docker电路通过读取检查。 楼层保持了3，散列和inode 检查点的序列匹配。 Deployment工作进程拥有前作的UID。 v2配置图和003迁移在单独的测试环境上被验证。 保护的边界要求保护一个独立的锚。

<a id="воспроизведение"></a>

## 复现

准备缓存的Docker配置图像和工具以及5个免费的内部子网。

~~~sh
mkdir -p tmp/dispatch-anchor-repro/scratch
python3 -I -B conformance/dispatchanchor/check.py \
  --output tmp/dispatch-anchor-repro/evidence \
  --scratch tmp/dispatch-anchor-repro/scratch \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --source-subnet 172.30.235.0/24 --policy-subnet 172.30.236.0/24 \
  --kind-subnet 172.30.237.0/24 --fence-subnet 172.30.238.0/24 \
  --anchor-subnet 172.30.239.0/24
~~~

[假设情况Docker](../../../../conformance/dispatchanchor/check.py) · [报告v2](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/anchored-report.json) · [工作状态的调节](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/working-floor-checkpoint.json) · [概要和日志](../../../../handoff/DISPATCH-ANCHOR-2026-11-11-evidence/qualification.json)

[原始文档](../../../../handoff/HANDOFF-DISPATCH-ANCHOR-2026-11-11.md)
