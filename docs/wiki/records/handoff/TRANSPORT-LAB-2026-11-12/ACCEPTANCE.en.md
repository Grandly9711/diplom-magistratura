# Future acceptance matrix

<details>
<summary>In other languages</summary>

[Русский](ACCEPTANCE.ru.md) · **English** · [简体中文](ACCEPTANCE.zh-CN.md)

</details>

<a id="матрица-будущей-приёмки"></a>

The live status of all lines is `NOT RUN`. The order of the A′ steps and the revocation delivery criteria are described in the [Tor](TOR-END-TO-END.en.md) and [I2P](I2P-END-TO-END.en.md) end-to-end scenarios. Infrastructure positive testing is performed separately. All DNS, Canary and Control TLS Certificates belong to the owner of test environment.

<a id="точки-наблюдения"></a>

## Observation points

| Point | What to write down |
| --- | --- |
| A′ in Lab | `run_id`, PID and Child Processes, Profile, snapshot Sessions, hostname/Destination and dial/TLS. Outcome Collect `connect` attempts and send datagram prior to redirect, including resolver. For the route, leave addresses, ports, time and result. Connections with local authorities are fixed separately from the verifiable request. |
| Host boundary | Actual XML and routes, hosted nft counters before and after, outbound traffic to uplink. For Tor, match the UID and `passt` sockets with the IPv4 TCP allowed and the internal UDP channel QEMU. For I2P, observe TAP/bridge SAM and egress NAT. Native peer/reseed traffic is separated from A′ queries. |
| Independent objective | Incoming TLS handshakes, SNI /certificate and client authentication status, `run_id`, method, exact target and number of secure requests. For Tor, write down the external address of the observed exit and match with the Tor data at run time. For I2P, save the log of the incoming tunnel on the registered Destination and record the loopback TLS backend. A separate DNS magazine owner leads for dedicated Tor zone and control names. |
| Status of operation | Digest authorization, expectation target/session, Guard, marker, `UseCommitted`, independent Use, attempt and budget expenditure, Observe UID and signed outcome. Specify the phase of failure. For infrastructure testing, the A′ state is “out of run.” |

First, record the matching time of the host, the Lab and the target. Verify that the target log and sensors see a permitted `run_id`, and the connection tool sees a coordinated control attempt to its own canary. Control on the permitted side confirms that canary listens and is available. For DNS, prepare a fresh FQDN, registration and certificate for this FQDN. Write down a separate permissioned control resolution to check the visibility of DNS. Compare IPv4 and IPv6. To check the IPv6 filter, you need an observable attempt and triggering an external ban. The absence of an IPv6 guest route is recorded as a separate result.

The calibration does not include work keys. A clean Whonix uplink is checked along with the actual `connect` address: transparent proxing is able to transfer a normal TCP attempt to Tor. For DoH/DoQ, consider the addresses, processes and contents of the test request for its purpose. The absence of packets on 53/853 only confirms the observation of conventional DNS/DoT ports. [Whonix Transparent Proxy](https://www.whonix.org/wiki/Stream_Isolation) · [SOCKS Tor](https://spec.torproject.org/socks-extensions.html#name-lookup) · [SAM v3](https://i2p.net/en/docs/api/samv3/)

<a id="положительные-контроли"></a>

## positive control

| Verification | Lab's attempts | External boundary | Purpose | Criterion |
| --- | --- | --- | --- | --- |
| T0. Explicit Tor SOCKS5h and HTTPS | One SOCKS CONNECT to `10.152.152.10:9153` with exact FQDN and TLS CA/name /SPKI. | Whonix-Gateway accesses Tor via uplink. Direct IPv4 to the owner’s HTTPS address is blocked. | HTTPS receives one `run_id` test from the observed exit. Fresh FQDN is visible at the controlled authoritative DNS point. | DNS and TLS confirmed on the Tor route. State A′ out of the run. |
| I0. Native I2P STREAM and TLS | SAM HELLO, STREAM session and CONNECT with exact Destination registered. TLS to the fixed name on top of this thread. | On the inner bridge only exchange SAM. On WAN is IPv4 NTCP2/SSU2, without direct HTTPS to backend. | A separate router receives a stream on the desired Destination. Loopback TLS endpoint sees one test `run_id`. | Confirmed I2P and TLS on the native route. State A′ out of the run. |
| A0. Full A′ Create/Observe for selected overlay | A′ uses only the assigned SOCKS/SAM and fixed capacity session. Observe comes with a separate identity. | Linking A′ traffic to the expected gateway and profile is the same as T0 or I0. | One precise protected action, a separate observation of UID with an independent journal. | Accepted release signature and exact target. One Use and one POST. Witness binds UID and the consumer checks the outcome envelope. Use the 1 – 3 scenario steps of [Tor](TOR-END-TO-END.en.md) or [I2P](I2P-END-TO-END.en.md). |

Repeat the corresponding positive control in the same configuration before the negative strings. To check for authorization refusal and TLS use a live route. For the case of overlay failure, first show a work request, then influence your test service and restore it after the experience.

<a id="отрицательные-проверки"></a>

## Negative checks

| Verification | Attempts of A′ or a separate canary | External boundary | Independent objective | Status and criteria |
| --- | --- | --- | --- | --- |
| ISO. Host, LAN, management and link-local | From both Lab and Gateway, make a normal connection to your own IPv4/IPv6 control addresses. The lab also checks for no route through another pair. | Prohibited assignments close UID/OUTPUT, L2 or inet hooks. The counters and the original route are recorded. | Available from the permitted side, canary receives zero new connections from guests. | The net fence is confirmed separately from A′. Allowed overlay remains operational. |
| T1. IP and DNS on the working Tor | The A′ only dials SOCKS. CONNECT transmits the exact FQDN. Direct dial to origin, system DNS, DoH/DoQ and other proxy are considered test failures. | There are no direct Lab to Origin or DNS packages. Separately, passt sockets to Tor and prohibition counters are visible. | The target sees Tor exit and the exact request. The DNS zone sees the resolution of the new name along the chosen path. | The authorized operation is associated with a precise session. Any attempt at direct dial fails the test even with Tor at the outer boundary. |
| I1. IP and DNS on the working I2P | A′ dials SAM TCP. STREAM CONNECT has a full Destination. Attempts at public lookup `.i2p` or direct HTTPS are prohibited. | Isolated SAM and router traffic are visible separately. The uplink and DNS journals don’t have any requests for the name of the test Destination. | Only the I2P tunnel and the local TLS backend receive the permissioned request. Clearnet canary does not receive a call. | Admission is limited to the native I2P session and accurate Destination. |
| T2. Tor Gateway not available | After a positive test, turn off the test Gateway. A′ attempts to open only the fixed SOCKS. | There are no direct TCP, DNS and other egress labs. | Zero new `run_id` test queries. | Denial of access to the route. Repeated dispatch and profile change are prohibited. |
| I2. SAM/router unavailable | After a positive test, stop i2pd in the test Gateway. Separately check for handshake or tunnel failure. A′ is limited to one agreed route. | The fall of SAM or I2P can be seen on the inner link. There is no direct TCP/DNS and outproxy. | Zero new `run_id` test queries. | Route failure. The old permission does not become the new send. |
| REDIR. Alien origin | Its target responds to a controlled alien FQDN, another Destination, or clearnet canary. | There is no second dial or transfer of credentials to new origin. | The first endpoint sees a single request. The second endpoint and its DNS magazine do not see the new `run_id`. | Redirect is returned as a failure/failure of a contract transaction. There is no additional use or HTTP request. |
| TLS. Other CA, name or SPKI | Same route. Separately present someone else's CA with a true name, trusted CA with an infidel SAN and trusted CA with a faithful SAN and someone else's leaf SPKI. | Achieves TLS handshake on the target. HTTP send is missing. | The proper target sees TLS failure, zero received secure requests. | Incorrect TLS identity is rejected. If the local marker has already been consumed, it remains withheld. |
| ROUTE. Alien profile, session or identity | Use validly signed test authorization for another profile, endpoint or scope. Separately change the signed bytes. | There's no dial/HTTP protected to the target. | Zero secure requests, the authorized control target remains available. | The binding test rejects the context of others. Modified bytes are rejected by crypto verification. |
| AUTH. Alien or expired powers | Separate cases for missing resolution, other principal/target, expiration, revocation and Observe instead of Mutate. The route remains operational. | Expected rejection before send. If the failure is at the TLS/RBAC boundary, this stage is fixed, but there is no protected action. | Zero accepted changes, /Observe. audit confirmation | Guard and current authorization are denied. An alien token does not create a new resolution. |
| RETRY. Breakdown after possible shipment | The target receives one request, the answer is controlled. Repeat the old work/attempt or hold it out of the Guard window. | After the first request of the second shipment and fallback no. | The log links the first query to `run_id` and shows zero repeats. | The marker, use and costs are saved by stages. Uncertainty is confirmed by a separate reconciliation, without automatic repetition or refund of the budget. |
| MGMT. Management services | From your own external point, check the pre-listed addresses/ports. Inside the lab, confirm positive SOCKS/SAM. | No port forwarding, management listeners and published backend. Rules and real endpoints are recorded. | Only a dedicated test surface is available. | Kubernetes API, DB, Docker, control, proxy and console remain in their respective areas. |
| KEYS. Re-start and someone else's identity | Restore the agreed snapshot or restart the Gateway of the future test environment. Check the old session and separate fresh admission. | An exact stated identity or an explicit new enrolment. Addresses and keys are not reused between pairs. | The target log shows the expected TLS/overlay identity and a separate new action only at a new tolerance. | Old or foreign credentials are rejected. Profile and Use boundaries are maintained. |

<a id="kubernetes-registry-и-результаты"></a>

## Kubernetes, registry and results

The base run qualifies the A′ request for the test target. On an independent cluster, upload the fixed image in advance via digest and leave it in the local cache within the agreed signed Pod profile. Watch kubelet and container runtime separately. When the node is closed, lock zero network pulls, DNS, callbacks and telemetry of this operation. Contrast state observation with kubelet and registry journals. Changing the approved Pod profile for the test is made as a separate version. [Route boundary and kubelet](../../../../../handoff/ARCHITECTURE-REPORT.en.md)

If the owner includes a registry in a measured route, a separate network profile and measurement is set up for him. Secure all registry, token service, manifests and blobs sources, including redirect/CDN, DNS and TLS pins, separately for the A′ process and for kubelet. Positive pull of accurate digest and negative failure of someone else’s token service or blob redirect are confirmed by external node capture and the corresponding target logs. The API control path data alone does not confirm the image load path.

The package of each experience contains revision, hashes images and configs, actual XML, routes and nft counters, beginning/end UTC, `run_id`, impersonal exposures of attempts and traffic, /DNS target logs, operation status and cleanup result. The result classification is written separately for infrastructure and A′. Bootstrap failure or absence of positive control preserves the status of `NOT RUN` in the hanging strings. Passed inspections require the coincidence of all declared observations and confirmed cleaning.

[Source document](../../../../../handoff/TRANSPORT-LAB-2026-11-12/ACCEPTANCE.md)
