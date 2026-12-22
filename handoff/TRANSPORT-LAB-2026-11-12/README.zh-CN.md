# 隔离传输实验室设计

<details>
<summary>其他语言</summary>

[Русский](README.md) · [English](README.en.md) · **简体中文**

</details>

[概览](../../README.zh-CN.md) · [模块目录](../../docs/wiki/modules.zh-CN.md)

方案规定虚拟机角色、Tor/I2P 路由及观测点。验收计划说明如何分别记录客户端、网关和 HTTPS 服务的行为。

**如何解读结果**

该资料是独立主机的实验计划。要判断运行网络，须取得包含时间与参与者的真实部署日志。

**对象与字段**

| 元素 | 含义 |
|---|---|
| 数据流与接收方 | 用途和流标识限定预期发布内容。读取方配置独立规定允许的路由与凭据。 |
| 观测位置 | 连接由客户端或代理观测，HTTP 请求由服务器处理程序记录，状态采纳由消费方记录。每项测量应注明观测方和时间。 |

实现 · [ACCEPTANCE.md](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.zh-CN.md)

[术语定义](../../docs/wiki/entities.zh-CN.md#feed) · [流程](../../docs/wiki/workflows.zh-CN.md#delivery) · [密码机制与镜像准入](../../docs/wiki/cryptography.zh-CN.md)

<a id="record"></a>

<a id="изолированный-стенд-tor-и-i2p-для-a"></a>

## 为A′隔离的测试环境 Tor和I2P

未来主机Debian 13 amd64与KVM/libvirt.的项目基于Git `def539d0e35ec9b869e93cf4eb949cab514df071`。 部署，州转移和所有现场检查都是`NOT RUN`状态。

- [运输和装订清单 A′](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.zh-CN.md)
- [推迟项目和恢复工作状态](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.zh-CN.md)
- [测试环境 的图像、配置、启动和删除](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.zh-CN.md)
- [验收汇总表和证据构成](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.zh-CN.md)
- [重新安装后的终到终Tor方案](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.zh-CN.md)
- [重新安装后的终到终I2P方案](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.zh-CN.md)

<a id="сеть-и-независимые-цели"></a>

### 网络和独立目标

~~~mermaid
flowchart LR
  subgraph Host["新装 Debian 13 · KVM/libvirt"]
    subgraph TorPair["Whonix · qemu:///session"]
      W["实验工作站 · 1 个网卡"] -->|"内部链路 · SOCKS 9153"| T["Whonix-Gateway · 2 个网卡"]
    end
    subgraph I2PPair["Debian · qemu:///system"]
      L["i2p-lab · 1 个网卡"] -->|"virbr-i2pl · SAM TCP 7656"| G["i2p-gateway · 2 个网卡"]
    end
    T -->|"passt · 按 UID 过滤 OUTPUT"| TO["选定的上行链路"]
    G -->|"virbr-i2pw · NAT · bridge 和 inet 过滤规则"| IO["选定的上行链路"]
  end
  TO --> TR["Tor 出口"]
  IO --> IR["原生 I2P"]
  TR -->|"HTTPS 443"| TT["自有 HTTPS 测试服务 · 独立节点"]
  IR -->|"I2P Destination · TLS"| IT["自有 I2P 测试服务 · 独立节点"]
~~~

| 夫妇 | 实验室 | 网关 | 独立目标 |
| --- | --- | --- | --- |
| Tor | 一个内部接口的Whonix-Workstation。 预期IPv4 `10.152.152.11`。 | Whonix-Gateway，内部IPv4 `10.152.152.10`和外部`passt`。 由SOCKS `10.152.152.10:9153`突出显示。 | 一个HTTPS - 控制服务，在超视网外的一个单独的节点上有一个公共的DNS和一个443端口。 |
| I2P | Debian，`172.30.50.2/24`在`aprime-i2p-lab`上是" ⁇ "。 路线只通向内部子网。 | Debian 与 `i2pd` 齐聚一堂。 SAM `172.30.50.1:7656` 进去吧 IPv4 `172.30.51.2/24`通过NAT大桥`172.30.51.1`。 | 在另一个I2P路由器上控制了本地目的地。 TCP隧道通过`127.0.0.1:8443`通往此节点的TLS服务。 |

该项目使用**`tor_exit_tls`**作为文凭简介。 选择标准 – 所有者可以放置其公开的HTTPS点，指定其DNS名称，CA和SPKI，并将查询与DNS和TLS期刊匹配。 如果放置公用点不符合作品要求，则由主人公将`tor_onion_mtls`的选择作为单独的剖面，并自带v3洋葱服务端点，mTLS并接受。 `direct_mtls`仍然是A′的控制配置。 [接受的运输量](../../docs/wiki/records/handoff/AGENT-CONTEXT.zh-CN.md#fixed-thesis-scope) · [名称分辨率通过Tor SOCKS](https://spec.torproject.org/socks-extensions.html#name-lookup)

原生`i2p_destination_tls`是一种可扩展性的示范。 两对都使用独立的驱动器，MAC，快照，目标身份，测试CA，客户端证书，发布密钥和证据目录。 对于纯粹的归属，运行依次进行。 Whonix 工作站I2P的员工电路通过I2P通过Tor。 单独的Debian网关用于本土测量。 [谁和I2P](https://www.whonix.org/wiki/I2P) · [谁的KVM](https://www.whonix.org/wiki/KVM)

目标属于测试环境的拥有者。 该路由首先在合成查询中进行测试，并具有独特的`run_id`。 对于独立节点上的未来端对端的Create/Observe，您需要一个带有私人API的实时Kubernetes，和一个固定目标的单独切入点。 该切入点仅在一个具有单独客户身份的命名空间中提供协调一致的行动。 物理`kube-system` UID绑定，执行前商定方法和路线。 DB，kubelet，Kubernetes API，KMS和节点管理仍保留在目标内部网络中。 HTTPS准备测试和真正的Kubernetes Create有单独的接受字符串。

<a id="границы"></a>

### 边界

主机被信任为高超卫视和规则的拥有者。 禁止的Egress Lab和客人转诊到主机，家用LAN，VPN，管理层和链接本地的，由外部客人检查。 外部配置文件被允许 IPv4。 IPv6在边界被丢弃。 对于`passt`，主机例外是IPv4回路回路上的两个UDP精确的QEMU套接字。 对于NAT的I2P，例外是ARP从WAN的NIC网关到大桥，如同下跳之前一样。 SOCKS和SAM可以从他们的实验室获得。 本地网关控制台和授权的超视距控制器被分离。 [Libvirt 界面格式](https://libvirt.org/formatdomain.html#userspace-connection-using-passt) · [沥青桥的倒塌](https://wiki.nftables.org/wiki-nftables/index.php/Bridge_filtering)

观察评价一个特定的A′过程的连接尝试，网关入侵，以及自目标日志。 Whonix可以通过Tor重新定向常规TCP。 因此，在测量模式中，透明的TCP/DNS-正反转被关闭，在实验室内部的`connect`尝试被单独记录。 剖面图描述了这条路径和这些边界的观测模型。 防止外部观察员的超视距和流量的相关性受到损害，包括在试验的限制之内。 [串流隔离](https://www.whonix.org/wiki/Stream_Isolation) · [何人限制](https://www.whonix.org/wiki/Warning)

<a id="саморевью-файлов"></a>

### 档案的自审

网络XML和四套NIC由本地的Relax NG libvirt电路以not模式通过xmllint验证。 地址，MAC，TAP名称，端口，模板设置和链接在文件之间被检查。 核内核中的可变规则的核查、发射和对矩阵的观测仍然处于NOT RUN状态。

<a id="открытые-вопросы-до-запуска"></a>

### 发射前的开放问题

1. 安全图像发布，测量可用的 CPU/RAM / 磁盘，检查 KVM，`passt`，AppArmor 和 出局的套接字所有者的 UID。
2. 指定上行链接并组装所有本地路线列表，LAN，VPN，管理，本地主机地址，以及IPv4金丝雀。 验证地址，MAC，TAP名称和带有签名存档和新主机的回路端口。
3. 指定一个公共DNS/TLS- 测试环境的拥有者和一个独立的I2P 目的地。 由 SAM 确定所签名的再播种、到期日期和允许连接预算的可信来源。
4. 就真正的Kubernetes及其与集群登记、会话和授权的关系谈判一个狭窄的切入点。 发布测试身份，政策，证书和有限的目标金丝雀。
5. 选择一种恢复工作权威的方法，使用独立的 检查点。 在重排前，请确认读取一个单独的加密副本，以及从您的存储中恢复密钥的能力。 外部登记册、库页图和信使在汇总表中分别核算。
