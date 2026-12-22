# Deployment on the new Debian 13

<details>
<summary>In other languages</summary>

[Русский](DEPLOY.ru.md) · **English** · [简体中文](DEPLOY.zh-CN.md)

</details>

<a id="развёртывание-на-новой-debian-13"></a>

The commands below are for the prepared new host and its synthetic guests. The live launch and rule checker have the status of `NOT RUN`.

<a id="дистрибутивы-и-подлинность"></a>

## Distributions and authenticity

| Image or package | What to get and how to check |
| --- | --- |
| Host Debian 13 amd64 | The official Debian ISO, `SHA512SUMS` and `SHA512SUMS.sign` of the same release. Verify the authenticity of the Debian CD key according to the official instructions, verify the signature of the sum file, then the exact SHA-512 ISO. [Debian images](https://www.debian.org/distrib/netinst) · [Image verification](https://www.debian.org/CD/verify) |
| Whonix-Gateway and Whonix-Workstation | The official stable archive of KVM amd64 with both QCOW2 and XML. Check the OpenPGP-signature of the archive by published key or signify-signature file sums and SHA-512 archive. Import XML from the same audited archive. [Release for KVM](https://www.whonix.org/wiki/KVM) · [Authenticity of Whonix](https://www.whonix.org/wiki/Verify_the_images) |
| Two Debian VM and `i2pd` | Debian 13 amd64 with proven installation ISO. To install the Lab without uplink, prepare a full installation media or standalone package set. For Gateway and the independent I2P node, take `i2pd` from the signed Debian APT, saving the version and checking the metadata and hashes packages. For the initial load of the router, prepare a signed SU3 with a proven source and current RouterInfo. [Debian package](https://packages.debian.org/trixie/i2pd) · [Reseed I2P](https://i2p.net/en/docs/misc/reseed/) |
| A′, container images and dependencies | Fixed Git revision, verified versions of toolchain, binary and OCI by digest. Import to the read-only carrier. Inside the Lab, use separate local storage and synthetic PKI, release, Witness, and outcome identities. |

In the Preparation Log enter the exact release and file names, fingerprint signing keys, digests, version KVM/libvirt, `passt`, nftables, i2pd and packet sources. The owner checks for updates and a trusted chain for the actually selected release.

<a id="подготовка-гипервизора"></a>

## Preparation of the hypervisor

1. On the new host, check hardware virtualization and `/dev/kvm`. Install from Debian QEMU/KVM, libvirt, virt-manager, nftables and supported `passt` for Whonix. Check `virt-host-validate qemu` and valid AppArmor profiles. Failure of `passt` due to a security profile stops Tor from being tested before a compatible configuration is selected. [Whonix KVM](https://www.whonix.org/wiki/KVM)
2. Whonix is a separate unprivileged UID with access to KVM and its own `qemu:///session`. Exclude access to system libvirt, Docker work, secrets and SSH-agent from your account. For I2P, use local administrative `qemu:///system`. Save and verify the existing host rules.
3. Verify physical uplink and all IPv4/IPv6 routes, host addresses, bridges, VLAN, VPN, and LAN. Reserve network names, MAC, TAP and loopback ports. The proposed I2P subnetworks should be checked against actual routes prior to network definition. In case of conflict, it is agreed to replace addresses in XML, networkd, nftables and SAM.
4. For both pairs, set disk limits. The initial size for the Gateway is 2 vCPU, 2 GiB RAM and 16 GiB discs, for the Lab – 2 – 4 vCPU, 4 – 8 GiB RAM and 32 GiB. For Whonix, check the limits with the imported image and QCOW2 format. Leave the local console, disable shared folders, SPICE clipboard/filetransfer, drag-and-drop, USB redirection, host devices, SSH-agent drip, guest control channels and access to the host Docker socket. Remove the installation media before measurements. Autostart VM turn off.

<a id="параметры-шаблонов"></a>

### Template parameters

Copy the templates into a separate directory for preparing a new host. Substitute agreed values and check for the absence of markers in copies. Tables are used by the names test environment. Check their priorities in full ruleset and no other DNAT rules for guests. `accept` of one base chain allows verification by the following chains. [The semantics of nftables](https://netfilter.org/projects/nftables/manpage.html)

| marker | Deployment value |
| --- | --- |
| `@WHONIX_UID@` | The actual numerical UID of a single Whonix session. Check the owner of the QEMU and passt sockets. |
| `@TOR_UPLINK_IF@`, `@I2P_UPLINK_IF@` | Actual permitted host interfaces. For I2P, use a single value in NAT XML and nftables. |
| `@TOR_BLOCK_V4@`, `@I2P_BLOCK_V4@` | Lists of actual addresses and CIDR host, LAN, VPN, management and control services in the nft set format. Enable globally routable local bands. For Tor, enable IP of an independent HTTPS target so that a direct route to it is blocked. For I2P, include clearnet canary and management addresses. The I2P backend itself has only a loopback. |
| `@TOR_GUEST_LAN_IF@` | The internal NIC name in Whonix-Gateway is compared to XML. |
| `@I2P_RESEED_SU3@` | The absolute local path to an approved SU3 signed inside the Gateway. |

Set the permitted values in advance. Prior to launch, `virt-xml-validate <file> network` checks network files, `virt-xml-validate <file> domain` checks the domain files collected by XML, and `nft --check -f <file>` checks the rendered tables on the new host. The result of checking files is supplemented with actual traffic and counters from the matrix. External traffic belonging to Tor or I2P and attempts of encrypted DNS to verify by process track, gateway sockets and target logs. [Checking XML libvirt](https://libvirt.org/manpages/virt-xml-validate.html)

<a id="tor-на-whonix"></a>

## Tor on Whonix

1. Compare two signed domain XML with [fragments of NIC](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-interfaces.xml). Gateway has the first `user/passt` interface and the second `udp` interface. Workstation has only a response `udp`. Keep the interfaces in order. For the tested template, the local ports QEMU `5577` and `6688` communicate on `127.0.0.1`. Confirm the scheme of a specific release. In XML, leave zero `portForward`, network management listeners and exchange devices. [Gateway XML upstream](https://github.com/Kicksecure/libvirt-dist/blob/master/usr/share/libvirt-dist/xml/Whonix-Gateway.xml) · [Workstation XML upstream](https://github.com/Kicksecure/libvirt-dist/blob/master/usr/share/libvirt-dist/xml/Whonix-Workstation.xml)
2. Under the Whonix user, define domains from prepared XML via `virsh -c qemu:///session define`. Compare `domiflist` and `dumpxml` with both VM. Prior to the first boot, apply [hostel](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-host.nft.in) through the `nft -f` rendered file. Host `OUTPUT` restricts outgoing UID sockets. Two exact pairs of UDP loopback for QEMU and IPv4 TCP are skipped through the permissioned uplink. Local addresses, IPv6 and direct DNS are blocked. Verify socket owners through `ps` and `ss -nup`/`ss -ntp` and confirm that samples have been taken to the correct counters. [Backend passt](https://libvirt.org/formatdomain.html#userspace-connection-using-passt) · [Passt's management](https://passt.top/builds/latest/web/passt.1.html)
3. Launch Gateway, wait for bootstrap Tor, then Workstation. Check the addresses of the internal network and the hours of guests. Make sure the SOCKS 9153 is listening to the internal address of Gateway `10.152.152.10`. Reserve the port behind the test lab. The A′ adapter offers only the SOCKS5 `NO AUTHENTICATION REQUIRED`. Check the `05 00` response from the listener and limit access to ACL from the next step. [Prepared SOCKS ports](https://www.whonix.org/wiki/Stream_Isolation)
4. In measurement mode on Gateway, combine [settings to disable transparent TCP/DNS](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-gateway-firewall.conf) with the user override of the selected release (`/usr/local/etc/whonix_firewall.d/50_user.conf` in the current schema). Read the firewall according to the release instructions. Apply [guest ACL](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-gateway-lab.nft.in) after checking the time and bootstrap. Repeat checks after reload. ACL leaves TCP 9153 on `10.152.152.11`’s internal NIC and closes this port on the rest of NIC. When changing the IP Workstation, adjust the exact ACL before starting the measurement. [Whonix Gateway user firewall](https://www.whonix.org/wiki/Whonix-Gateway_Security_Hardening) · [Disabling Transparent Proxy](https://www.whonix.org/wiki/Stream_Isolation#Disable_Transparent_Proxying)
5. For positive infrastructure control on Lab, perform one HTTPS request to your target with explicit SOCKS5h, CA check and leaf SPKI, without auto-transfer by redirect. Use a client with a known binary origin and confirm the path to capture and log the target. A unique FQDN must be registered for the experience in advance.

~~~sh
curl -q --noproxy '' --proxy socks5h://10.152.152.10:9153 \
  --proto '=https' --tlsv1.3 --cacert "$LAB_CA" --pinnedpubkey "$LAB_SPKI" \
  --cert "$LAB_OBSERVE_CERT" --key "$LAB_OBSERVE_KEY" \
  --max-time 25 "https://$LAB_FQDN/probe/$RUN_ID"
~~~

In the example, `LAB_SPKI` has a `sha256//BASE64` format for curl. All files and names refer to a trial target with synthetic PKI. If a prepared client is launched via a Whonix wrapper, check the actual SOCKS endpoint along the process track.

<a id="нативный-i2p"></a>

## Native I2P

1. Create two Debian VM with a local console and installation media, without a temporary front-end interface from Lab. Ask [interfaces](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-interfaces.xml) in `devices` of the collected domains. Check the exact MAC and TAP names. [Libvirt domain format](https://libvirt.org/formatdomain.html)
2. On a host with VM off, render [network](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-internal.xml), [NAT - network](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-uplink.xml.in) and [bridge and inet filters](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-host.nft.in). Check XML and download the test environment tables. Then run `virsh -c qemu:///system net-define` for both networks and `net-start` by their names. The inner bridge does not have IP, DHCP, DNS and uplink. The NAT is owned by the WAN NIC Gateway. Check bridge addresses attached to TAP and no IPv6 link-local on lab bridges. On dedicated bridges, disable IPv6 before guests load. The bridge filter rejects IPv6 from lab ports, and the inet closes routed IPv6. [Libvirt networks](https://libvirt.org/formatnetwork.html#network-config-with-no-gateway-addresses) · [NAT and libvirt filtering](https://libvirt.org/firewall.html)
3. Set up a static IPv4 inside the guests. For systemd-networkd, use [Lab](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-lab.network), [Gateway LAN](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-gateway-lan.network) and [Gateway WAN](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-gateway-uplink.network) files. Enable one network manager for these NIC s. Lab will leave only the connected route, disable stub/fallback DNS and check the actual solver configuration. Gateway has to turn off IPv4/IPv6 forwarding and configure the bridge between NIC. The internal SAM receives the local STREAM TCP.
4. Install i2pd from verified packages only in Gateway. Apply [router configuration](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-gateway.conf.in) and exclude factory client/server tunnels in actual downloadable directories. Included are IPv4 peer transports NTCP2/SSU2, signed local reseed, SAM `172.30.50.1:7656` and loopback console. Outproxy, proxy listeners, I2CP, I2PControl and UPnP are turned off. There is no incoming pass on the home router. Check out the actual listeners, including SAM UDP, and availability of only SAM TCP with an internal Lab. On the host, L2 allows only ARP and an accurate TCP SAM between assigned TAP, IPv4, and MAC. Packets to the host and other networks are discarded. [i2pd settings](https://docs.i2pd.website/en/latest/user-guide/configuration/) · [NTCP2 and SSU2](https://i2p.net/en/docs/overview/transport/)
5. Once the tunnels are ready, start the Lab. Check SAM handshake and separate STREAM to registered full Destination controlled target. On its independent router, use [server-side TCP tunnel](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-target-tunnel.conf) to `127.0.0.1:8443`. Enter the target TLS name, CA and SPKI. Link the answer to the tunnel log and TLS service over `run_id`. `HELLO REPLY RESULT=OK` confirms readiness of SAM listener. For the test, leave the STREAM session control socket open. Through a separate socket, perform HELLO and STREAM CONNECT with Destination fixed. After a positive result, perform TLS on top of the same thread. [SAM v3](https://i2p.net/en/docs/api/samv3/) · [i2pd server tunnels](https://docs.i2pd.website/en/latest/user-guide/tunnels/)
6. To deliver snapshot on an independent target router, prepare [separate TCP feed tunnel](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf) for `127.0.0.1:8444`. Its key and public Destination stand out separately from the Kubernetes tunnel. Prior to launch, compare exports of Destination, TLS-pin and SnapshotID by [publication profile](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.en.md#сверка-туннеля-и-tls-пинов).

<a id="исходники-снимки-и-экспорт-журналов"></a>

## Sources, snapshot and journal exports

Create one off base snapshot of each pair after checking the network and before entering test keys. Link the name snapshot to the digest image and configuration. For different pairs, release separate test keys. For measurement, export only approved paths through `git archive` from the audited revision, adding synthetic fixtures, checksum and offline dependencies. Connect the image to a separate read-only disk. Check its composition by allowlist and view the contents on PKI work, tokens and kubeconfig.

Narrow export from the guest – structured text recordings through the local console. Pcap and host rules are saved on the hypervisor side, target logs are saved on an independent node. For volumetric guest files, use a separate limited virtual drive, disable it after VM stops and retrieve files in read-only mode via an isolated tool. Guest FS is considered untrustworthy. Filter control sequences and secrets, save valid evidence with hashes and UTC timestamps.

<a id="остановка-и-снятие"></a>

## Stop and take off

1. Stop experiments, save journals, snapshot configurations, checksums and required evidence. Close test ingresses for independent purposes, revoke test credentials, and keep validated evidence separately.
2. Turn off Lab, then Gateway. Check `domstate`. For Whonix, remove the definition of only two test environment-owned VM via `virsh -c qemu:///session undefine` with exact names. For Debian I2P, perform the equivalent in `qemu:///system`. Compare the disks and snapshots on fixed inventory.
3. After disabling both I2P VM, stop and delete the `aprime-i2p-lab` and `aprime-i2p-uplink` definitions via `net-destroy` and `net-undefine`. Delete only the test environment `inet aprime_whonix`, `inet aprime_i2p` and `bridge aprime_i2p_link` tables and their separate include. Compare the rest of the tables with the original snapshot. Guest ACL is removed along with the laboratory system.
4. Remove only discs and snapshot test environment clearly recorded in inventory after proof check. Working backups and a separate key storage are serviced according to their plan.

[Source document](../../../../../handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md)
