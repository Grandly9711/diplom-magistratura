# Argo CD 实验环境中的 NeGNU SHUE 控制面板

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

此目录仅提供控制面板源码。先停止面板，再按原结构复制到独立且已配置的实验目录。需要本地 Git、K3s、Argo CD、镜像 A 和 B、发布配置、Syft、kubectl 包装脚本及[已应用迁移 001 和 002 的 PostgreSQL](../../sql/argoverify-audit/README.zh-CN.md)。准备受限的 private 目录及其中的 id、观察器和数据库配置，以及 config、images、public、workdir、tools 和 REVISION。将凭据、密钥、程序、日志和 K3s 数据保存在仓库之外。

将 STAND 设为实验目录的绝对路径，在仓库根目录构建 Linux 程序。

```bash
go -C cmd/negnu build -mod=readonly -buildvcs=false -o "$STAND/tools/negnu" .
CGO_ENABLED=0 go -C cmd/negnu build -mod=readonly -buildvcs=false -o "$STAND/tools/vault" ./vault
```

<a id="record"></a>

## 首次登记

仅在新实例上运行以下步骤。日志应已有记录且 private/audit-checkpoint.json 已通过核验。若怀疑数据遭篡改，请从可信备份恢复原存储和固定的公钥，切勿从可疑数据库重新登记。

```bash
cd "$STAND"
umask 077
./anchor.py init
./operators.py init firstadmin
openssl req -x509 -newkey rsa:3072 -nodes -keyout private/panel.key -out private/panel.crt -days 365 -subj /CN=localhost -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1'
./access-setup.sh
./operators.py passwd firstadmin
python3 -I -B -u lab/server.py
```

后续使用实验环境的 start.sh，它在 PostgreSQL 启动后执行 access-setup.sh。账户库、固定公钥和签名卷会保留。手动关闭时依次停止面板、用户服务 shue-live-anchor，再运行 ./anchor.py stop。将本地证书指纹与浏览器显示的指纹核对。仅在本机使用端口。面板地址为 https://localhost:18768/，示例接口 /health 和 /service 位于 127.0.0.1:18767。

## 权限

| 面板角色 | 允许的操作 |
| --- | --- |
| operator | 查看状态和近期摘要，部署 A 或 B，恢复 A，测试就绪状态，扫描和核验报告 |
| auditor | 查看和调查事件，下载 JSONL、SBOM 和签名检查点 |
| admin | 以上两组权限，设置回滚策略和暂停采样 |
| probe | 使用服务令牌读取受限的 /state 并调用 POST /run/sample |

这些权限仅适用于面板。Argo CD、Kubernetes、操作系统和 PostgreSQL 分别授权。实验环境所有者从终端管理账户。不要向操作员开放所有者的终端、Docker 和 private 文件。

```bash
./operators.py add ivan operator
./operators.py add olga auditor
./operators.py list
./operators.py role ivan auditor
./operators.py disable ivan
./operators.py enable ivan
./operators.py passwd ivan
```

交互输入 15 至 128 个字符的密码。private/operators.sqlite3 保存独立加盐的 scrypt 结果。连续失败五次后暂停一分钟。修改密码、角色或停用账户后，下一次请求即失效。会话在内存中最长保留八小时，空闲三十分钟后失效。状态轮询和日志搜索不会延长时限。服务器核验 Origin、会话和独立请求令牌。可按用户名或 login_session 搜索。登录失败时 claimed_name 只是所填名称。账户管理记录操作系统用户编号。

## 核验与测试

```bash
./anchor.py check
python3 -I -B test_checkpoint.py
python3 -I -B test_access.py
```

首个测试使用固定标识的本地 PostgreSQL 18 镜像建立临时数据库和密钥，检查数据修改、重算哈希链和截断。权限测试需要运行中的 A 版本。程序创建以 test- 开头的账户，执行采样后停用账户。审计事件保留。若中断，请检查并停用残留测试账户。

参阅[外部核验协议与限制](../../sql/argoverify-audit/README.zh-CN.md#外部核验)。核验失败时禁止面板命令及自动回滚。Argo CD 同步、观察与诊断独立运行。
