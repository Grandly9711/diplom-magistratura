# 在新的Debian 13部署

<details>
<summary>其他语言</summary>

[Русский](DEPLOY.ru.md) · [English](DEPLOY.en.md) · **简体中文**

</details>

<a id="развёртывание-на-новой-debian-13"></a>

以下命令是针对准备中的新主机及其合成嘉宾。 现场发射和规则检查器具有`NOT RUN`的状态。

<a id="дистрибутивы-и-подлинность"></a>

## 分发和真实性

| 图像或软件包 | 买什么 怎样检查 |
| --- | --- |
| 主机 Debian 13 amd64 | 同版官方Debian ISO，`SHA512SUMS`和`SHA512SUMS.sign`。 根据官方指示验证Debian CD密钥的真实性，验证总和文件的签名，然后验证准确的SHA-512 ISO。 [Debian 图像](https://www.debian.org/distrib/netinst) · [图像校验](https://www.debian.org/CD/verify) |
| 盖特韦和工作站 | KVM amd64官方稳定档案 兼有QCOW2和XML。 请检查access-date=中的日期值 (帮助) OpenPGP - 以已公布的密钥或符號簽署文件總和和與SHA-512的檔案簽署。 从同一被审计的档案中导入XML。 [KVM 释放](https://www.whonix.org/wiki/KVM) · [Whennix 的认证](https://www.whonix.org/wiki/Verify_the_images) |
| 2台Debian VM和`i2pd` | Debian 13 amd64 配有经证明的安装ISO。 要安装Lab而不上行链路，准备完整的安装介质或独立包集。 对于Gateway和独立的I2P节点，从签名的Debian APT中取下`i2pd`，保存版本并检查元数据和哈希值包。 对于路由器的初始负载，准备一个经验证的源头和当前RouterInfo的已签名的SU3。 [Debian 软件包](https://packages.debian.org/trixie/i2pd) · [重播I2P](https://i2p.net/en/docs/misc/reseed/) |
| A′、 容器图像和依赖性 | 固定Git修订版，由摘要验证工具链，二进制和OCI版本。 导入只读载体。 在实验室内部，使用单独的局部存储和合成PKI，释放，Witness，以及结果身份。 |

在"准备日志"中输入准确的释放和文件名称，指纹签名密钥，摘要，版本KVM/libvirt，`passt`，nftables，i2pd和包源。 拥有者检查更新，并检查实际选中的释放的可信链条。

<a id="подготовка-гипервизора"></a>

## 超视线的准备

1. 在新主机上，检查硬件虚拟化和`/dev/kvm`。 从 Debian QEMU/KVM 安装，libvirt，virt- 管理器，nftables 并支援 Whonix 的 `passt`。 请检查access-date=中的日期值 (帮助) `virt-host-validate qemu`和有效AppArmor配置文件。 `passt`由于安全配置而失败，在选择兼容配置之前阻止了Tor的测试。 [谁的KVM](https://www.whonix.org/wiki/KVM)
2. Whonix是一个单独的无特权UID，可以访问KVM和自己的`qemu:///session`。 从您的账户中排除对系统 libvirt，Docker 的工作，秘密和 SSH-agent 的访问。 对I2P，使用当地行政`qemu:///system`。 保存并验证现有的主机规则。
3. 校验物理上行链路和所有IPv4/IPv6路线，主机地址，桥梁，VLAN，VPN，以及LAN。 保留网络名称，MAC，TAP和回路端口。 在网络定义之前，应当对照实际路线检查拟议的I2P子网络。 在发生冲突时，商定替换XML、网络d、nftables和SAM中的地址。
4. 对于两对，设定磁盘限制。 网关的初始大小是 2 vCPU，2 GiB RAM 和 16 GiB 碟片，为实验室 - 2 – 4 vCPU，4 – 8 GiB RAM 和 32 GiB。 对于Whonix，用导入的图像和QCOW2格式检查限制。 离开本地控制台，禁用共享文件夹，SPICE clipboard/filetransfer，拖放，USB重定向，主机设备，SSH-agent滴滴，客机控制通道和访问主机Docker套接字。 在测量前移除安装介质。 自动启动 VM 关闭。

<a id="параметры-шаблонов"></a>

### 模板参数

将模板复制到一个单独的目录，用于准备一个新的主机。 替换商定值，并检查是否缺少复制的标记。 表格按名称测试环境使用。 检查他们的优先级 在完整的规则 和没有其他DNAT规则的宾客。 一个碱链的`accept`允许通过下列链进行验证。 [Nfables 的语义](https://netfilter.org/projects/nftables/manpage.html)

| 标记 | 部署价值 |
| --- | --- |
| `@WHONIX_UID@` | 单曲Whonix会话的实际数字UID。 检查 QEMU 和 passt 套接字的拥有者。 |
| `@TOR_UPLINK_IF@`, `@I2P_UPLINK_IF@` | 实际允许的主机接口。 对于I2P，在NAT XML和nftables中使用单个值。 |
| `@TOR_BLOCK_V4@`, `@I2P_BLOCK_V4@` | 实际地址列表和CIDR主机，LAN，VPN，管理和控制服务以nft集格式发布。 启用全球路由本地频段。 对于Tor，启用独立的HTTPS目标的IP，从而阻断通往它的一条直接路线。 对于I2P，包括清网金丝雀和管理地址。 I2P后端本身只有回转。 |
| `@TOR_GUEST_LAN_IF@` | Whonix-Gateway中的内部NIC名称与XML作比较。 |
| `@I2P_RESEED_SU3@` | 在Gateway内签名的获得批准的SU3的绝对本地路径。 |

提前设定允许的值。 发布前，`virt-xml-validate <file> network`检查网络文件，`virt-xml-validate <file> domain`检查XML收集的域文件，而`nft --check -f <file>`检查新主机上提供的表格。 检查档案的结果由表格中的实际流量和计数器补充。 属于Tor或I2P的外部流量，并试图加密DNS，以通过进程轨道，网关套接字和目标日志进行验证。 [正在检查 XML libvirt](https://libvirt.org/manpages/virt-xml-validate.html)

<a id="tor-на-whonix"></a>

## Whennix 上的Tor 数据

1. 将两个签名域名XML与[NIC碎片](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-interfaces.xml)比较。 Gateway拥有第一个`user/passt`接口和第二个`udp`接口。 工作站只有响应`udp`。 保持接口的秩序。 对于测试的模板，本地端口QEMU `5577`和`6688`在`127.0.0.1`上通信。 确认具体释放的计划。 在XML中，保留0`portForward`，网络管理听器和交换设备。 [上游网关XML](https://github.com/Kicksecure/libvirt-dist/blob/master/usr/share/libvirt-dist/xml/Whonix-Gateway.xml) · [上游工作站XML](https://github.com/Kicksecure/libvirt-dist/blob/master/usr/share/libvirt-dist/xml/Whonix-Workstation.xml)
2. 在 Whennix 用户下，通过 `virsh -c qemu:///session define` 定义从准备的 XML 定义域。 将`domiflist`和`dumpxml`都比作VM。 在第一个启动前，通过已渲染的`nft -f`文件应用[招待所](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-host.nft.in)。 主机`OUTPUT`限制输出的UID套接字。 QEMU和IPv4 TCP的两对精确的UDP回转通过允许的上行链路跳过。 本地地址，IPv6和直通DNS被封锁。 通过`ps`和`ss -nup` / `ss -ntp`验证套接字所有者，并确认样本已被带入正确的计数器。 [后端通过](https://libvirt.org/formatdomain.html#userspace-connection-using-passt) · [帕斯特的管理](https://passt.top/builds/latest/web/passt.1.html)
3. 发射网关，等待靴子Tor，然后工作站。 请检查access-date=中的日期值 (帮助) 内网地址及嘉宾时间。 确保SOCKS 9153正在监听Gateway `10.152.152.10`的内部地址。 保留试验室后面的港口 A′适配器只提供SOCKS5 `NO AUTHENTICATION REQUIRED`。 请检查access-date=中的日期值 (帮助) 收听者给出的`05 00`响应，并限制从下一步进入ACL。 [准备 SOCKS 端口](https://www.whonix.org/wiki/Stream_Isolation)
4. 在Gateway上的测量模式中，将[禁用透明 TCP/DNS 的设置](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-gateway-firewall.conf)与所选发行的用户覆盖(`/usr/local/etc/whonix_firewall.d/50_user.conf`在当前的计划中)结合起来。 根据发布指令读取防火墙。 在检查时间和靴子后应用 [来宾ACL](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-gateway-lab.nft.in)。 重新装入后重复检查。 ACL在`10.152.152.11`的内部NIC上离开TCP 9153，并在NIC的其余部分关闭这个港口。 在改变IP工作站时，在开始测量前调整准确的ACL。 [Whonix 网关用户防火墙](https://www.whonix.org/wiki/Whonix-Gateway_Security_Hardening) · [禁用透明代理服务器](https://www.whonix.org/wiki/Stream_Isolation#Disable_Transparent_Proxying)
5. 对于实验室的正基础设施控制，执行一个HTTPS请求，向您的目标明确SOCKS5h，CA检查和叶子SPKI，不通过重定向自动传输。 使用一个具有已知二进制源的客户端，确认捕获和日志目标的道路。 必须事先登记一个独特的FQDN来获取经验。

~~~sh
curl -q --noproxy '' --proxy socks5h://10.152.152.10:9153 \
  --proto '=https' --tlsv1.3 --cacert "$LAB_CA" --pinnedpubkey "$LAB_SPKI" \
  --cert "$LAB_OBSERVE_CERT" --key "$LAB_OBSERVE_KEY" \
  --max-time 25 "https://$LAB_FQDN/probe/$RUN_ID"
~~~

在例子中，`LAB_SPKI`具有一个`sha256//BASE64`格式的卷曲。 所有文件和名称都指一个带有合成PKI的试验目标。 如果一个准备的客户端通过Whonix包装器启动，请检查沿过程轨迹实际的SOCKS 服务端点。

<a id="нативный-i2p"></a>

## 原生I2P

1. 创建两台Debian VM，配有本地控制台和安装介质，不使用Lab的临时前端接口。 在 `devices` 中询问 [接口](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-interfaces.xml) 所收集域。 请检查access-date=中的日期值 (帮助) 准确的MAC和TAP名称。 [Libvirt 域格式](https://libvirt.org/formatdomain.html)
2. 在一个带VM关机的宿主上，使[网络](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-internal.xml)，[NAT - 网络](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-uplink.xml.in)和[桥和输入过滤器](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-host.nft.in)。 请检查access-date=中的日期值 (帮助) XML并下载测试环境表格。 然后用它们的名字运行 `virsh -c qemu:///system net-define` 的网络和 `net-start`。 内桥没有IP，DHCP，DNS和上行链路。 NAT由WAN NIC Gateway拥有。 检查附在TAP上的桥址，没有IPv6链接-在实验室桥上局部。 在专用桥上，在客人加载前禁用IPv6。 桥滤波器拒绝实验室端口的IPv6，信封关闭了路由的IPv6。 [自由网络](https://libvirt.org/formatnetwork.html#network-config-with-no-gateway-addresses) · [NAT 和 libvirt 过滤](https://libvirt.org/firewall.html)
3. 在客人内部设置静态IPv4。 对于系统网络化，使用[实验室](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-lab.network)，[网关 LAN](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-gateway-lan.network)和[网关 WAN](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-gateway-uplink.network)文件。 为这些 NIC s 启用一个网络管理器。 Lab将只离开连接的路由，禁用stub/fallback DNS，并检查实际的解析器配置。 网关必须关闭 IPv4/IPv6 转发并配置 NIC 之间的桥。 内部SAM接收本地STREAMTCP。
4. 仅在Gateway中从已核实的软件包中安装 i2pd。 应用[路由器配置](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-gateway.conf.in)，在实际可下载目录中排除工厂客户端/服务器隧道。 包括IPv4对等传输NTCP2/SSU2，已签名的本地重播，SAM `172.30.50.1:7656`和回转控制台。 外置代用，代理收听器，I2CP，I2P控制以及UPnP关闭。 主路由器上没有通行证 请检查access-date=中的日期值 (帮助) 包括SAM UDP在内的实际收听者，且只有SAM TCP具有内部实验室。 在主机上，L2只允许ARP和在指定的TAP，IPv4和MAC之间准确的TCP SAM。 寄件到主机和其他网络被丢弃。 [i2pd 设置](https://docs.i2pd.website/en/latest/user-guide/configuration/) · [NTCP2 和 SSU2 键](https://i2p.net/en/docs/overview/transport/)
5. 一旦隧道准备好了 开始实验室工作 请检查access-date=中的日期值 (帮助) SAM握手并分离STREAM以注册完整目标控制目标。 在其独立的路由器上，使用[服务器侧 TCP 隧道](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-target-tunnel.conf)到`127.0.0.1:8443`。 输入目标TLS名称，CA和SPKI。 将答案与隧道日志和TLS服务连接到`run_id`上空。 `HELLO REPLY RESULT=OK`确认SAM听众准备就绪。 对于测试，请离开 STREAM 会话控制套接字。 通过单独的套接字，执行HELLO和STREAM CONNECT，并固定目标。 取得正结果后，在同一线条上方表演TLS。 [SAM v3](https://i2p.net/en/docs/api/samv3/) · [i2pd 服务器隧道](https://docs.i2pd.website/en/latest/user-guide/tunnels/)
6. 为了在一个独立的目标路由器上交付快照，为`127.0.0.1:8444`准备[单独的 TCP 种子隧道](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf)。 它的钥匙和公共目的地与Kubernetes隧道隔绝。 在发射前，将目标、TLS-pin和SnapshotID的出口比对为[出版物简介](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.zh-CN.md#сверка-туннеля-и-tls-пинов)。

<a id="исходники-снимки-и-экспорт-журналов"></a>

## 来源、快照和日记出口

检查网络后，在输入测试密钥前，每对创建一个 快照。 将名称快照与摘要图像和配置链接起来。 对于不同的对子，释放单独的测试键。 对于测量，只通过经审计的修订后的`git archive`导出经批准的路径，添加合成测试夹具，校验和离线依赖。 将图像连接到一个单独的只读磁盘。 通过允许列表来检查其组成，并在PKI作品，符号和kubeconfig上查看内容。

从嘉宾的窄导出 – 通过本地控制台进行结构化的文字录音。 Pcap和主机规则保存在超视星等一侧，目标日志保存在一个独立的节点上。 对于量子嘉宾文件，使用单独的有限虚拟驱动器，在VM停止后将其禁用，并通过一个孤立的工具以只读模式检索文件。 客服FS被认为不可信。 过滤控制序列和机密，用哈希值和UTC倍贴保存有效证据。

<a id="остановка-и-снятие"></a>

## 停下来，起飞吧

1. 停止实验，保存日记，快照配置，校验和所需的证据。 密切检验侵入独立目的，吊销检验合格证，将审定的证据分别保存。
2. 关闭实验室，然后Gateway。 请检查date=中的日期值 (帮助) `domstate`。 对于Whonix，删除只有两个测试环境 - 拥有的VM通过`virsh -c qemu:///session undefine`的定义，并有确切的名字。 对于Debian I2P，在`qemu:///system`中执行等效。 比较固定库存的磁盘和快照。
3. 在同时解除I2P VM 功能后，通过`net-destroy`和`net-undefine`停止并删除`aprime-i2p-lab`和`aprime-i2p-uplink`定义。 仅删除测试环境 `inet aprime_whonix`，`inet aprime_i2p`和`bridge aprime_i2p_link`表格及其单独内容。 将其他表格与原来的快照进行比较。 客人ACL与实验室系统一起被移除。
4. 仅删除在验证后在库存中清晰记录的盘片和快照 测试环境。 工作备份和一个单独的钥匙储存根据它们的计划提供服务。

[原始文档](../../../../../handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md)
