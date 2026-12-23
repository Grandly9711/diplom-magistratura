# Argo CD 配置的 PostgreSQL 审计日志

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

审计模式独立于 OperationStore。请创建专用数据库，依次应用两项迁移，并为五个服务角色分别设置 LOGIN 凭据。实验环境使用 PostgreSQL 18。

| 角色 | 权限 |
| --- | --- |
| negnu_audit_owner | NOLOGIN，拥有模式和函数 |
| negnu_audit_observer | 追加观察记录和状态确认 |
| negnu_audit_panel | 追加面板事件，包括回滚意图 |
| negnu_audit_cli | 记录批准和核验结果 |
| negnu_audit_checks | 记录 TLS 和可用性测试 |
| negnu_audit_reader | SELECT、哈希链核验和导出 |

服务角色没有直接执行 INSERT、UPDATE、DELETE、TRUNCATE 和 DDL 的权限。SECURITY DEFINER 根据 session_user 限制事件类型。数据库分配时间、身份和连续编号。每条记录包含前一条哈希、自身 SHA-256 及事件数据，观察通过时还包括 DSSE。锁定 head 行以串行写入，事件和链头一起提交。核验检查哈希、编号、链接和链头。

<a id="record"></a>

## 配置

1. 管理员创建数据库，使用 psql 和 ON_ERROR_STOP=1 依次执行 001_audit.sql 和 002_security_events.sql。角色在实例内全局生效，请隔离实例或先协调名称。
2. 若已安装 001，仅运行 002 并核对升级前后检查点。通过管理连接设置独立凭据。URL 文件置于 Git 以外，权限设为 0600。每份文件指定单一 PostgreSQL 主机、数据库和用户，使用 sslmode=verify-full 和可信 CA。实验环境仅允许数字回环地址使用 sslmode=disable。
3. 在 OBSERVER.json 中加入 "AuditProfile": "/path/to/observer.url"。开启审计后，negnu once 和 watch 在发布状态前写入事件，并在 Kubernetes 响应后写入确认。审计失败会返回错误。缺失确认意味着发布结果未定。留空沿用原有行为。
4. 面板可调用 negnu audit-append PANEL.url EVENT.json，其中 Kind、Subject 和 Payload 受 SQL 限制。数据库身份标识组件，操作员身份由组件声明。
5. 使用读取角色执行下列命令。

```bash
negnu audit-check READER.url > checkpoint.json
negnu audit-check READER.url checkpoint.json
negnu audit-history READER.url
negnu audit-export READER.url > audit.jsonl
```

核验返回 valid、entries 和 head，错误或不匹配时返回非零退出码。历史记录显示最近 200 条面板事件和异常观察，导出按顺序包含全部记录。请将检查点和导出独立保存并启用不可变保留策略。管理员可能重写内部一致的数据库，获授权的写入方也可能提交虚假信息。请依据可信发布许可单独核验 DSSE。

Git、Kubernetes 和 PostgreSQL 各自提交事务。回滚前先记录意图，再更新 Git，随后记录结果和新的签名核验。若记录不完整，请核对仓库和集群。实验环境由本地面板协调回滚。

## 搜索与调查

迁移 002 在追加前确定严重级别。对于旧记录，negnu_audit.security_events 在读取时计算级别，保留内容和哈希。observation 字段将旧确认与观察关联，否则旧事件使用独立的 event-<seq> 标识。

| 级别 | 示例 |
| --- | --- |
| critical | TLS 证书或 SPKI 拒绝、B 替换 A、回滚中止 |
| high | 签名无效、状态写入失败、Degraded、连接或 HTTP 错误、测试失败 |
| warning | Progressing、策略变更、回滚意图、组件差异、符合预期的 TLS 拒绝 |
| info | 正向对照、已核验的恢复、常规事件 |

用读取角色通过标准输入提供 JSON。一次查询最多返回最新的 26 行，面板显示 25 行并根据第 26 行判断是否还有结果。将 before 设为最后显示的序号。条件以 AND 组合。可按 JSON 文本、序号或跟踪标识搜索，忽略大小写。

```bash
echo '{"severity":"critical"}' | negnu audit-query READER.url
echo '{"actor":"negnu_audit_checks","search":"changed_SPKI"}' | negnu audit-query READER.url
echo '{"trace":"ID_ИЗ_ВЫБРАННОЙ_СТРОКИ"}' | negnu audit-query READER.url
negnu approve TARGET.json RELEASE_PRIVATE.pem --audit CLI.url
negnu verify TRUST.json REPORT.dsse UID GENERATION --audit CLI.url
```

命令行记录结果和文档摘要。使用 --audit 时日志必须可用。单次操作请在 OBSERVER.json 中填写 AuditTrace，并在 verify 的 --audit CLI.url 后提供相同标识。watch 中留空以区分各周期。权限由 PostgreSQL session_user 确定。HTTP 传输记录信任错误、超时、服务不可用和 300 以上的状态码。早期本地配置错误写入 stderr。

迁移后由管理员在临时数据库运行 psql -X -v ON_ERROR_STOP=1 -f test_security.sql。测试验证权限、每个角色内 event_id 的重试和冲突及四个级别，最后回滚。数据准确性仍由来源负责。

## 外部核验

[Argo CD 实验面板](../../scripts/negnu-panel/README.zh-CN.md) 在 payload.operator、payload.role、payload.login_session 中记录账户、角色和调查标识。这些字段不包含 Cookie 和 CSRF 密钥。登录和权限拒绝的级别为 high。可用 search 查询用户名。

negnu audit-check 在一次 REPEATABLE READ 事务中按序读取记录，在本地对 body::text 重算 SHA-256，核对序号、前驱、链头和可选的可信检查点。未指定检查点时仅验证所提供记录的内部一致性。

实验脚本 anchor.py 先使用 private/vault.pub 验证前一次签名，再核对完整日志。日志增加时，[vault](../../cmd/negnu/vault/main.go) 要求序号递增且前驱匹配。Ed25519 签名覆盖格式域、序号、哈希、前驱和时间。每份日志使用独立密钥和卷。每约 15 秒或按需核验。面板在更改 Git 前确认意图。失败时检查数据库、容器、卷和固定公钥，切勿重新初始化。

可使用预先信任的公钥离线核验已下载的签名检查点。

```bash
./tools/vault verify private/vault.pub < receipt.json
./anchor.py check
```

第一条命令核验单份签名。第二条将最新检查点与日志核对。shue-live-vault 容器无网络连接，私钥和签名记录位于 PostgreSQL 无权访问的 shue-live-receipts 卷中。已确认前缀中的篡改或删除可以被检测。恢复数据仍需独立归档。

初始登记、主机、Docker 和固定公钥必须可信。风险包括上次检查点后的修改、虚假新事件、服务中断，以及对核验程序和面板提供不同视图。为应对主机失陷，应采用独立管理域、存储和备份。全量扫描仅在实验规模上验证。
