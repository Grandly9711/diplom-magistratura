# 本地工作送货线路v2

<details>
<summary>其他语言</summary>

[Русский](WORK-LOCAL.md) · [English](WORK-LOCAL.en.md) · **简体中文**

</details>

<a id="локальный-рабочий-контур-доставки-v2"></a>

`aprime-delivery-work`电路服务于一个单独注册的`observation_witness`流。 OperationStore，独立的地板和回路 mTLS - 单独装箱的饲料。 在工作进程发布后，在2第二次间隔时组成发射继电器和消费者。

<a id="развёртывание"></a>

## 部署

首次推出时，`work-local.py init`使用已有的真NeGNU SHUE测试夹具来记录初始签名输入。 登记期间需要临时种类和OpenBao。 有两种PostgreSQL s，饲料，继电器和消费者。 重复的`init`对于一个已有目录失败，保持了先前记录的状态。

团队使用[配置文件](README.zh-CN.md)的本地图像，并准备了资格工具。 指定缓存类型、 kubectl、 显示和 OCI 图像的现有路径。

~~~sh
python3 -I -B scripts/docker-delivery/work-local.py init \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI" \
  --kind-subnet 172.30.227.0/24
~~~

创建的`tmp/delivery-work/delivery.env`包含本地路径和标记`d4aa3ed5`。 `tmp/delivery-work`目录将两个PGDATA，检查点，配置和证书分开。 此目录旨在保存发射之间的状态。 中继器拥有TLS访问源和排队，消费者获取饲料和地板。 私人出版密钥可单独提供给一个一次性出版单位的指挥部。 对于初始注册，TLS证书和根Witness有效期最长为7天。 每个签名的事件都会保存一个30秒的窗口。

<a id="состояние-и-перезапуск"></a>

## 状态和重新启动

~~~sh
docker compose --env-file tmp/delivery-work/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-delivery-work ps
docker compose --env-file tmp/delivery-work/delivery.env \
  -f scripts/docker-delivery/compose.yaml -p aprime-delivery-work logs --tail 80
~~~

使用相同参数的`docker compose stop`来停止您的日程。 使用`up -d --no-build --pull never`启动调度。 现有的数据库和feed可以在手动停机后由`docker start aprime-delivery-work-operationstore aprime-delivery-work-floor aprime-delivery-work-feed`命令启动。 PostgreSQL将配置和服务器TLS文件与数据一起存储。

<a id="защищённый-create-через-proxy"></a>

## 通过代理服务器安全创建

对于创造工作进程，在Docker Compose `aprime-delivery-work`项目中增加了一个单独的局部范围。 它包括自己的OperationStore，政策负责人和Dispatch管理局，分三个PostgreSQL和Kubernetes两种永久形式。 目前的OperationStore出版物，独立地板和检查点用于检查轮廓的安全性。 创建状态存储于`tmp/dispatch-work`。 每个PostgreSQL都得到自己的PGDATA和TLS。 `/var`中的kind数据从项目部分的`tmp/dispatch-work/kind-data`连接。

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py init \
  --kind "$APRIME_KIND" --kubectl "$APRIME_KUBECTL" \
  --cilium-manifest "$APRIME_CILIUM_MANIFEST" --oci-directory "$APRIME_OCI"
~~~

`init`使用缓存图像和现实世界的录用，Guard和Executor v2。 操作员的靴子为`test-ns/test-app`注册一个本地版本。 验证独立的 COMMIT 后创建代理执行。 在验证中，一个单独的Option证书从Kubernetes中读取UID，一个审计将它与一个单一的Creat(英语：Creature)联系起来。 同样的任务必须重复，而不使用第二个POST。

代理在[编写配置文件](dispatch-compose.yaml)中运行一次性工作。 4个内部网络将其与注册的PostgreSQL和Kubernetes连接。 客户端，政策负责人阅读器，Dispatch权威客户端和当前工作文件都与只读连接。 行政上的kubeconfig，PGDATA和签名密钥与本地运算符分别存储。 在重启之间存储容器和种类存储数据。 任务容器结束并保存退出代码为Docker。

在对新工作进行独立审批后，运营商向Dispatch管理局登记，并将`proxy.json`，`request.json`和`capsule.json`放入`tmp/dispatch-work/work/<WorkID>`。 在`Executor.Policy.PolicyFile`中，指定`/work/capsule.json`。 发射使用了节省下来的容器、路线和图像的针头。

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py run <WorkID>
~~~

校验组读取保存 Create，有效Deployment，3个存储器和地面与检查点。 它检查了原来的UID，局部消耗和外部分辨率，以及安装的Docker配置文件。 您需要操作员 kubeconfig 从范围注册中获取。

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-local.py verify --kubectl "$APRIME_KUBECTL"
~~~

长期地方范围证书发放时间为30天。 根据现行的v2规则，对每项工作进行Guard时间、放行授权、资格和政策胶囊检查。 送货旋转调度器维持其TLS集。 Creative 范围证书的更新仍然是操作员的程序。 如果任务准备后第一次发射中断，`attempt.json`在决定下一步行动之前，会帮助验证标记和外部分辨率。

<a id="переход-действующего-create-на-v2"></a>

### 现有创建到 v2 的过渡

团队使用目前的OperationStore，政策主管，Dispatch管理局和类型。 它增加了一个单独的PostgreSQL锚及其PGDATA，CA，LOGIN和内部网络。 前一个 Create 和 Deployment 被保存。 对于新工作，同样的命名空间突出了`test-ns/test-app-anchor`的个人车道和确切目标。 原变种者在Kubernetes中被召回，其日志的原始标记被存储在停放的瞄准锚中。

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-anchor-local.py \
  --kubectl "$APRIME_KUBECTL" --anchor-subnet 172.30.239.0/24 \
  --output tmp/dispatch-anchor-rollout
~~~

代理v2在[编曲](dispatch-anchor-compose.yaml)加载中得到单独的只读挂载`/anchor`。 在正数创建和重复检查后，`dispatch-local.py run`会选择v2的固定配置。 `dispatch-local.py verify`还交叉检查一个独立的主播。 `verify --legacy`旗读取原创和原创Deployment。

过渡在操作员的目录中保存`anchor-transition.json`。 发射开始后，结果不明，首先检查的是WorkID，SQL Use和Kubernetes审计。 该期刊排除了在不确定状态下自动推出另一部作品。

[期刊保护简介。](../../sql/dispatchanchor/README.zh-CN.md) · [Dispatch权力机构的部署和恢复](../../sql/dispatchfence/README.zh-CN.md)

<a id="переход-действующего-create-на-v3"></a>

### 现有创建到 v3 的过渡

操作员在单独的PostgreSQL连续性登记册中登记前锚的实际化身。 登记册使用自己的PGDATA，CA，范围为mTLS，LOGIN，内部的Docker网络没有公布的端口。 代理仅通过只读上载`/continuity`从[编写配置文件](dispatch-continuity-compose.yaml)连接其LOGIN文件。

~~~sh
python3 -I -B scripts/docker-delivery/dispatch-continuity-local.py \
  --kubectl "$APRIME_KUBECTL" --continuity-subnet 172.30.243.0/24 \
  --output tmp/dispatch-continuity-rollout
~~~

命令持有装运锁并保存`tmp/dispatch-work/continuity-transition.json`。 它应用锚移和Dispatch管理局，检查旧的SQL呼叫的撤销，并停止前作Create的范围。 对于v3，则突出显示`test-ns/test-app-continuity`的个人车道和确切目的。 之前的Deployment s仍在使用中。 目前的Kubernetes变异器和审计器在不重启该类型的情况下被重新使用。 新签的发行经过了授权者，摄入和卫兵。

在HTTP 201 之后，注册调节，审计和独立观测及重开故障，团队主播`operator-v3.json`。 从现在开始，`dispatch-local.py run`和`verify`使用v3。 在过渡时期，工作人员`run`拒绝。 如果对装运的答复没有得到确认，操作员在继续工作前将检查所节省的`AttemptedWork`、SQL用途并进行审计。 `verify --anchor-v2`读取了前一个锚定的Creative及其停止范围，`verify --legacy`读取了原始条目。 两次检查都使用Deployment直播和存储日志事实。

[恢复锚地和确认连续性](../../sql/dispatchcontinuity/README.zh-CN.md)

<a id="восстановление-рабочего-реестра-v3"></a>

### 恢复v3工作登记册

在将登记簿转移到新的PostgreSQL时，单独的PGDATA和范围化的TLS客户端固定在v3载体记录中。 之前的集装箱被守卫直到确认为止。 逻辑副本保存了先前的身份记录，在外部回执确认之前拒绝创建。 操作员标记`continuity-recovery-pending.json`关闭了不完全过渡时的正常发射。

`verify`在确认后，将历史关联到Creative Creative 与其原始的未修改文件，并单独验证有效的注册确认和当前范围为LOGIN。 以下任务从`operator-v3.json`分配到目前的TLS路线。

[备份和确认程序](../../sql/dispatchcontinuity/README.zh-CN.md#бэкап-и-восстановление-самого-реестра)

<a id="плановый-бэкап-рабочего-реестра"></a>

### 计划备份工作登记册

在安装备份迁移后，运行一个单独的操作员容器。 它每天在03:00莫斯科执行当前开始和下一个时段。 出错后，尝试会在15分钟或最近的新槽中重复。

~~~sh
python3 -I -B scripts/docker-delivery/start-dispatch-continuity-backup-docker.py
docker logs --tail 10 aprime-delivery-work-dispatch-continuity-backup
~~~

档案存放在`tmp/dispatch-continuity-backups/scheduled/ГГГГ-ММ-ДД`私人目录中。 计划发射采用相同的调度锁和TLS服务锁。 当登记册被恢复或旋转时，检查会推迟备份。 在录制成功事件之前，她从Dispatch管理局重新阅读回执，并将SHA-256与已出版的档案联系起来。 当在同一槽重新启动时，用于有效注册的回执允许您使用已有的归档。 试图在没有独立的回执的情况下存档，创建新的目录。

服务运行时会使用现有的工作循环图像和Docker `unless-stopped`政策。 它的工作没有网络，有只读根f和状态挂载。 允许在两个常见锁的档案目录和文件中记录到主机。 Docker Socket赋予服务一个可信赖的本地操作员权限。 日历和TLS服务有不同的容器。

使用`docker stop aprime-delivery-work-dispatch-continuity-backup`来停止进程。 发射指挥部的召回将检查并恢复这个容器。

<a id="проверка-доставки"></a>

## 交货检查

~~~sh
python3 -I -B scripts/docker-delivery/work-local.py verify
~~~

核查为新鲜的Witness本地密钥创造了两个事件，向标准出版商发布，并等待工作继电器和消费者的确认。 在事件之间，它只重启了这段线路的三个服务，并检查了所保存的地板状态。 报告引用了修订、摘要和检查点序列。 在明确发射时进行核查。 时间表只提供已经公布的事件。

<a id="ротация-tls-и-продление-witness"></a>

## TLS 旋转和 Witness 扩展

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py rotate --days 30
~~~

团队将新的CA放入Docker，并为三个TLS边界各放一个密钥。 OperationStore有单独的继电器读者和出版商证书，地板有单独的排队和消费作家证书，feed有单独的读者证书。 服务器 SPKI 和 pin feed 读取器 更新时有相应的证书。 默认的术语为30天，参数指定了从1到365的整数天。

从出版商和消费者手中延长现有Witness根的注册期限。 手动命令要求新的最后期限要晚于目前的最后期限。 发布者v2在安装同一流的下一期修订时应用了设定的最后期限。 重复同样的修订需要准确的上一个字节。 在切换前，检查本地的检查点和独立楼层。 切换后，检查相同的字节，root，mission和OID角色。 更新现有电路时，需要从当前来源重新组装`tmp/delivery-work/bin/aprime-pod-trust-state-job`。

开关期间，规划师和喂养站。 PostgreSQL重读TLS设置，使用相同的PGDATA。 仅编译中继和消费者以挂载新的配置文件。 成功需要从两个规划者读取，四个SQL角色的新TLS连接，以及阅读与预期的摘要的种子。 个人连接验证先前客户证书的失败。

封闭的TLS文件副本和完成的日志存储在`tmp/delivery-work/tls-rotations`中。 暂时的CA密钥在从一个孤立的目录中释放后被移除。 当发生切换错误时，团队会尝试完成回收。 如果进程中断，`tls-rotation-pending.json`仍保留，恢复将触发例行检查。 也可以手动运行。

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py recover
~~~

追偿只要其证书和注册有效，就返回上一代人。 在词尾，它使用准备的生成。 如果到期，队伍在人工启动或计划检查时会发布30天的新链条。 旧计划保存在新计划旁边。 结果是在新的mTLS连接和与检查点对楼层的字节调节之后记录的。 如果样本被拒绝，日记会继续开放。 旋转，恢复和`work-local.py verify`使用单一的本地服务锁。

<a id="автоматическое-обслуживание-до-истечения-срока"></a>

## 期满前的自动化服务

本地Docker - 连续线的操作员可以检查是否有扩展阈值。 她从PGDATA，证书和客户链，TLS feed和Witness注册截止日期读取了这两个数据库的有效表单证书和CA。 这项决定是尽早作出的。

~~~sh
python3 -I -B scripts/docker-delivery/rotate-local-tls.py check --days 30 --renew-before-days 7
~~~

由于`current`配置，容器和地板状态保持不变。 过去7天，检查导致30天的定期轮换。 登记日期较晚时仍然有效。 如果当前事件仍有窗口打开，且无法确认是否交付，则`deferred-live-delivery`会被验证。 下一次发射会重复测试。 不完整的开关首先通过日志恢复。

调度在单独的容器`aprime-delivery-work-maintenance`中执行。 它检查发射时间以及莫斯科时间00:00，06:00，12:00和18:00的时间。 Docker在`unless-stopped`政策上与恶魔一起发射容器。 每次检查限时4分钟，如果失败，则保存以下日历发射。 通常的停留可以让已经开始的检查完成。

~~~sh
python3 -I -B scripts/docker-delivery/renewal-cron.py remove
python3 -I -B scripts/docker-delivery/start-renewal-docker.py
docker logs --tail 10 aprime-delivery-work-maintenance
~~~

本地的Docker 套接字作为运营商的主管部门可供服务容器使用。 它允许您旋转并重新启动服务。 容器工作时没有网络，有只读根f和检查点防写。 PGDATA和Witness私人签名密钥以空挂载方式关闭。 中继和消费者继续使用自己的有限权力。

要暂停检查，请使用`docker stop aprime-delivery-work-maintenance`。 重新启动`start-renewal-docker.py`恢复。 Docker 保存一个大小有限的检查日志。
