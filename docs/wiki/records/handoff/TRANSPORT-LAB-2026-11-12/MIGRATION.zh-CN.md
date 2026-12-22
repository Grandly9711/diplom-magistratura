# 转至重新安装

<details>
<summary>其他语言</summary>

[Русский](MIGRATION.ru.md) · [English](MIGRATION.en.md) · **简体中文**

</details>

<a id="перенос-до-переустановки"></a>

未来服务窗口的顺序。 传输、恢复和运行在新主机上是`NOT RUN`。 测试环境训练状态和数据分别储存。

<a id="инвентарь"></a>

## 库存

| 怎样保存 | 复制后的组成和核实 |
| --- | --- |
| `/home/user/Documents/code/diplom-magistr` 存储器 | Worktree，`.git`，refs，本地承诺，索引，隐藏，reflog，不复杂和无法追踪的文件。 单独考虑必要的被忽略文件，外部工作树，Git常见目录，备用模块，子模块和如果可用的话LFS。 取Git捆可实现的故事，与完整抄本进行比较。 |
| 文凭和考试 | `/home/user/Documents/ChatGPT/reviw`，用于附件，管理者的档案，原始日志，明细表和SHA-256，审计表。 从`tmp`中找到测试材料。 历史包和链接以检查原始修改。 |
| 工作执行 | `tmp/delivery-work`，发射配置和子目录 checkpoint/publication. 分离原OperationStore和独立层的数据，角色 /OID和TLS - pins，出版历史，工作报告，relay/consumer队列，注册状态 Witness。 写确切的序列，SHA-256和字节的检查点，地板，源修订，root，注册和当前化身。 |
| 工作调度v3 | `tmp/dispatch-work`，运营商记录 Work并签名 回执，OperationStore，政策主管 Dispatch权威与使用杂志，独立主播和注册。 保存路由主锚，图，兼容图像，独立的档案，以及外部的回执。 要善待保存etcd状态，UID状态，注册状态，有效RBAC状态和录取规则。 |
| 执行图像和依赖性 | 记录图像IDs/digests，平台，版本的Docker/Compose，kind/Kubernetes，PostgreSQL，Go和迁移。 必要时，准备一个封闭的OCI - 输出准确的图像和依赖缓存，以便自主回收。 检查登记能力 和有固定的文物。 |
| 秘密和接触 | SSH/Git，Docker注册号，Kubernetes运营商，PostgreSQL TLS/LOGIN，KMS，签名密钥，和root保管器都单独存放在一个加密存储器中。 验证访问恢复，指纹和负责的所有人。 将秘密记录在已关闭的目录中。 |

无法追踪的文件和索引状态由文件副本保存。 Git捆绑包含Git-便携式物体和参考物。 `git worktree list --porcelain`列表和绝对的`--git-common-dir`显示副本的额外目录。 在单独的列表中，如果需要从运行本和env中检查外部路径，例如`/home/user/Documents/diplom-magistr-main/tmp/security-tools`中的工具，如果这些路径是恢复所需的。 写入所使用的二进制选项的版本和摘要。 未跟踪的数据和本地的Git对象被认为是机密的。 [Git 捆绑](https://git-scm.com/docs/git-bundle)

<a id="граница-имеющегося-архива"></a>

## 现有归档的边界

`tmp/dispatch-continuity-backups/`档案存储了`pg_dump -Fc`逻辑电路的`dispatch_continuity_core`和`dispatch_continuity_api`带有明细表。 前次检查的回执 No 4与SHA-256存档，检查点注册，活动化身，源容器，锚头和摘要日记有关。 回执由**Dispatch管理局**持有，在档案馆外。 在清单中包括该行的复制件，并分别保存目前的管理局及其历史。 [备份和确认程序](../../../../../sql/dispatchcontinuity/README.zh-CN.md#бэкап-и-восстановление-самого-реестра) · [回执 №4](../HANDOFF-DISPATCH-CONTINUITY-BACKUP-SCHEDULE-2026-11-12.zh-CN.md)

单独保留PostgreSQL全球和角色约束，TLS和注册，Dispatch管理局，主播，政策主管，既包括OperationStore，独立层和消费者检查点，Kubernetes和Witness。 对于PostgreSQL的每个实例，要固定版本和系统标识符，OID数据库，计划，角色，表位，WAL和恢复方法。 选择一个具有所需WAL的一致逻辑倾置或物理备份。 对于一个寒冷的PGDATA文件副本，首先停止相应的PostgreSQL并打开所有实例卷。 对于状态的容器，卸载图像保留图像。 数据存储在备份存储中。 [PostgreSQL保留](https://www.postgresql.org/docs/18/backup.html) · [工作 Docker - 电路](../../../../../scripts/docker-delivery/WORK-LOCAL.zh-CN.md)

<a id="окно-обслуживания-перед-стиранием-диска"></a>

## 清除磁盘前的服务窗口

1. 记录Git `HEAD`，索引状态，工作diff和未跟踪列表。 为加密媒体选择文件和目录。 以 Git 常见目录和所需的审查材料保存存储器。 秘密和私人州分为准入类。
2. 关闭新的Work和出版物。 等待授权任务完成并记录未知结果，活动权限，以及独立使用。 暂停预定的注册备份，以便操作员发布最终的回执。 在 TLS 旋转之外指定窗口。 对于一个标准的最后档案，6个检查过的集装箱必须继续运行，排队的排水一直排满，并关闭新的记录。 移除稳定的地板和检查点，并记录如何封锁之前的路线。
3. 如果使用v3登记册的合格逻辑修复，则删除最终存档，并在外部条目停止后获得回执。 将原Docker 服务端点 封装。 虽然运营商仍在通过本地的Docker执行器读取旧数据库，但在最新的回执上将最终的`seal_source`标记写到Dispatch管理局。 印后关源。 将独立管理局本身及其地位保存在受保护副本中。 将原作丢失到标记需要关闭时单独验证 Create。
4. 在最后标记之后，停止写作服务，为其它领域预定。 保持外部的检查点和地板状态与它们的回滚域分离。 包括表列编号回执，摘要，时间和范围设置，停止顺序，未完成作品的状况和源版本。
5. 在另一个媒体的单独加密副本上，检查明细表和SHA-256。 禁用、 再次打开和在干净目录中解开。 比较Git `HEAD`，refs，`git fsck --full`，索引，工作diff，未跟踪和可用材料。 检查 检查点，解析数据库档案以及从单独的存储设施获取密钥的能力。 从这份副本中，在下列步骤中，在封闭工作路线的孤立数据库中进行试取。 将检查标记与载体分开。 在删除前完成检查。

Git录音的一个例子是未来窗口的切片。 `backup_dir`指向一个已经挂载的加密介质上的新私人目录。 文件复制命令是在对被忽略的文件，秘密，工作树，和PostgreSQL数据进行清点后选择的。

~~~sh
umask 077
repo='/home/user/Documents/code/diplom-magistr'
git -C "$repo" rev-parse HEAD > "$backup_dir/HEAD.txt"
git -C "$repo" worktree list --porcelain > "$backup_dir/worktrees.txt"
git -C "$repo" status --porcelain=v1 -uall -z > "$backup_dir/git-status.z"
git -C "$repo" diff --binary > "$backup_dir/worktree.diff"
git -C "$repo" diff --cached --binary > "$backup_dir/index.diff"
git -C "$repo" bundle create "$backup_dir/diplom-magistr.bundle" --all HEAD
git -C "$repo" bundle verify "$backup_dir/diplom-magistr.bundle"
~~~

<a id="восстановление-рабочего-контура"></a>

## 恢复工作线路

在一个封闭调度的孤立的新主机上安装试卷，停止relay/consumer/maintenance，并停用自动启动工作服务。 在每个选定方法中恢复PostgreSQL。 校验遵守方案，版本，roles/OID，身份，TLS的标注，日志和旧的使用条目。 Docker 识别码和地址，经实际轮廓重新安装检查后，并进行必要的操作员登记。 操作员文件的副本是核对的基础。

- 地面由外部准确的头部恢复，个人恢复力和确认的化身。 用独立的地板比较本地字节和SHA-256 检查点。 以相同的顺序和不同的字节，让消费者关闭。 如果确认预付款项，主管当局将按规定向前滚动。 在新卷上，写出新的inode。 检查原始出版物的审计情况和签名情况。 [平面修复](../ADR-2026-11-08-FLOOR-REINCARNATION.zh-CN.md)
- 登记册由最后的回执、源栅栏、现场锚和Dispatch管理局启动。 在确认之前，新创造必须拒绝。 新鲜的瞄准镜LOGIN和TLS的披针附着在目前的物理基座上。 如果独立日记和楼层出现共同损失或回滚，请关闭工作记录。 旧树的新复制品本身并不能恢复已丢失的过时事实。 [恢复工作的资格 v3](../HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.zh-CN.md)
- 将现有的部署与UID，API注册和RBAC作比较。 "独立观察报"证实了之前的情况。 合格后，为单独的新鲜Work打开许可范围。 旧的和不确定的交易须定期调节。 更新时间表，核实地板和检查点的安全性。

为VM培训，出口选定的Git修订和合成包。 加密的复制，工作PKI和访问权限仅在恢复操作电路时使用。

[原始文档](../../../../../handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.md)
