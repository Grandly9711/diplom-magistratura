# Isolated transport-lab design

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The design assigns VM roles, Tor/I2P routes and observation points. The acceptance plan identifies client, gateway and HTTPS-service evidence.

**How to interpret the result**

The package is a plan for a separate host. Claims about a working network require timestamped deployment logs identifying the participants.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [ACCEPTANCE.md](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.en.md)

[Definitions](../../docs/wiki/entities.en.md#feed) · [Algorithm](../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

<a id="record"></a>

<a id="изолированный-стенд-tor-и-i2p-для-a"></a>

## test environment Tor and I2P isolated for A′

The project for the future host Debian 13 amd64 with KVM/libvirt. is based on Git `def539d0e35ec9b869e93cf4eb949cab514df071`. Deployment, state transfer and all live checks are `NOT RUN` status.

- [Inventory of transport and bindings A′](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.en.md)
- [Delaying the project and restoring working status](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/MIGRATION.en.md)
- [Images, Configurations, Launch and Removal of test environment](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.en.md)
- [Acceptance matrix and evidence composition](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.en.md)
- [End-to-end Tor scenario after reinstallation](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/TOR-END-TO-END.en.md)
- [End-to-end I2P scenario after reinstallation](../../docs/wiki/records/handoff/TRANSPORT-LAB-2026-11-12/I2P-END-TO-END.en.md)

<a id="сеть-и-независимые-цели"></a>

### Network and independent objectives

~~~mermaid
flowchart LR
  subgraph Host["Fresh Debian 13 · KVM/libvirt"]
    subgraph TorPair["Whonix · qemu:///session"]
      W["Workstation · Lab · 1 NIC"] -->|"internal link · SOCKS 9153"| T["Whonix-Gateway · 2 NIC"]
    end
    subgraph I2PPair["Debian · qemu:///system"]
      L["i2p-lab · 1 NIC"] -->|"virbr-i2pl · SAM TCP 7656"| G["i2p-gateway · 2 NIC"]
    end
    T -->|"passt · UID-based OUTPUT filter"| TO["Selected uplink"]
    G -->|"virbr-i2pw · NAT · bridge and inet filters"| IO["Selected uplink"]
  end
  TO --> TR["Tor exit"]
  IO --> IR["Native I2P"]
  TR -->|"HTTPS 443"| TT["Owned HTTPS fixture · separate node"]
  IR -->|"I2P Destination · TLS"| IT["Owned I2P fixture · separate node"]
~~~

| Couple | Lab | Gateway | Independent objective |
| --- | --- | --- | --- |
| Tor | Whonix-Workstation with one internal interface. Expected IPv4 `10.152.152.11`. | Whonix-Gateway, internal IPv4 `10.152.152.10` and external `passt`. Highlighted by SOCKS `10.152.152.10:9153`. | A HTTPS-controlled service with a public DNS and a 443 port on a separate node outside the hypervisor network. |
| I2P | Debian, `172.30.50.2/24` on `aprime-i2p-lab`. The route is only to the internal subnet. | Debian with `i2pd`. SAM `172.30.50.1:7656` inside. IPv4 `172.30.51.2/24` via NAT Bridge `172.30.51.1`. | Controlled native Destination on another I2P router. The TCP tunnel leads to the TLS service of this node via `127.0.0.1:8443`. |

The project uses **`tor_exit_tls`** as a diploma profile. Selection Criterion – the owner can place his public HTTPS point, assign his DNS name, CA and SPKI, and match the query with the DNS and TLS journals. If the placement of a public point is incompatible with the requirements of the work, the choice of `tor_onion_mtls` is issued by the owner as a separate profile with its own v3 onion endpoint, mTLS and acceptance. `direct_mtls` remains the control profile of A′. [Transport volume accepted](../../docs/wiki/records/handoff/AGENT-CONTEXT.en.md#fixed-thesis-scope) · [Name resolution via Tor SOCKS](https://spec.torproject.org/socks-extensions.html#name-lookup)

Native `i2p_destination_tls` is a demonstration of extensibility. Both pairs use separate drives, MAC, snapshot, target identity, test CA, client certificates, release keys and evidence directories. For pure attribution, runs are performed in turn. The Whonix staff circuit for I2P in Workstation leads I2P through Tor. A separate Debian Gateway is used for native measurement. [Whonix and I2P](https://www.whonix.org/wiki/I2P) · [Whonix KVM](https://www.whonix.org/wiki/KVM)

The targets belong to the owner of test environment. The route is first tested on a synthetic query with a unique `run_id`. For a future end-to-end Create/Observe on an independent node, you need a real one-time Kubernetes with a private API and a separate entry point for a fixed target. The entry point only serves concerted actions in one namespace with separate client identities. Physical `kube-system` UID binding, methods and routes are agreed upon prior to implementation. DB, kubelet, Kubernetes API, KMS and node management remain in the target’s internal network. The HTTPS Readiness Test and the real Kubernetes Create have separate acceptance strings.

<a id="границы"></a>

### Boundaries

The host is trusted as a hypervisor and owner of the rules. Prohibited egress Lab and guest referrals to the host, home LAN, VPN, management and link-local are checked outside guests. The external profile is allowed IPv4. IPv6 is discarded at the border. For `passt`, the host exception is two UDP precise QEMU sockets on an IPv4 loopback. For the NAT I2P, the exception is ARP from the WAN NIC Gateway to the bridge as before next hop. SOCKS and SAM are available from their Lab. The local gateway console and authorized hypervisor control are separated. [Libvirt interface format](https://libvirt.org/formatdomain.html#userspace-connection-using-passt) · [Filtration of nftables bridges](https://wiki.nftables.org/wiki-nftables/index.php/Bridge_filtering)

Observation evaluates connection attempt of a specific A′ process, gateway egress, and self-target log. Whonix can redirect regular TCP via Tor. Therefore, in the measurement mode, transparent TCP/DNS- proxing is turned off and `connect` attempts within the Lab are separately recorded. The profile describes this path and the model of observation at these boundaries. Protection against compromise of the hypervisor and correlation of traffic by an external observer are included in the limitations of the experiment. [Stream Isolation](https://www.whonix.org/wiki/Stream_Isolation) · [Whonix Restrictions](https://www.whonix.org/wiki/Warning)

<a id="саморевью-файлов"></a>

### Self-review of files

Network XML and four sets of NIC are verified by local Relax NG libvirt circuits via xmllint in nonet mode. Addresses, MAC, TAP names, ports, template settings and links are checked between files. Verification of nftables rules in the kernel, launch and observations on the matrix remain in the status of NOT RUN.

<a id="открытые-вопросы-до-запуска"></a>

### Open Questions Before Launch

1. Secure image releases, measure available CPU/RAM/disc, check KVM, `passt`, AppArmor and the actual UID of the outbound socket owner.
2. Assign uplink and assemble a list of all local routes, LAN, VPN, management, local host addresses, and IPv4 canary. Verify addresses, MAC, TAP names and loopback ports with a signed archive and a new host.
3. Appoint the owner of a public DNS/TLS- test environment and an independent I2P Destination. Determine the trusted source of the signed reseed, expiration date and allowable connection budget by SAM.
4. Negotiate a narrow entry point for real Kubernetes and its relationship to cluster registration, session and authorization. Release test identities, policies, certificates and limited target canary.
5. Choose a way to restore working authorities with independent checkpoint. Before reinstalling, confirm reading a separate encrypted copy and the ability to recover keys from your storage. External registry, kubelet pulls and tokens are accounted for separately in the matrix.
