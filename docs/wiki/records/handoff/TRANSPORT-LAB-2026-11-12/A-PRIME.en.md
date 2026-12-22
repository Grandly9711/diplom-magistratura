# A′ transport under audited revision

<details>
<summary>In other languages</summary>

[Русский](A-PRIME.ru.md) · **English** · [简体中文](A-PRIME.zh-CN.md)

</details>

<a id="транспорт-a-на-проверенной-ревизии"></a>

The table below captures the initial inventory. The current configuration is given in the sections for each transport.

Inventory made in Git `def539d0e35ec9b869e93cf4eb949cab514df071`. Local work and transfer materials are taken into account according to a separate instruction. Network checks of this stage have the status of `NOT RUN`.

| Profile | Planning and verification of claims | Actual sending and reading | Status test environment |
| --- | --- | --- | --- |
| `direct_mtls` | SQL admission and release authorization. | Work protected Create via proxy v3 and separate Observe. The previous reception took place in another Docker circuit. | Basic control. New run of `NOT RUN`. |
| `tor_exit_tls` | Recognised in the plan, SQL admission and release authorization. | SOCKS - adapter and protected slice Executor/Observe `NOT IMPLEMENTED`. | Selected for the project. Through run `NOT RUN`. |
| `tor_onion_mtls` | Recognised in the plan, SQL admission and release authorization. | Onion adapter and protected slice Executor/Observe `NOT IMPLEMENTED`. | A backup option for the owner. Through run `NOT RUN`. |
| `i2p_destination_tls` | Control unsupported in the plan test. This profile is missing from the current release authorization and SQL admission set. | SAM - adapter and versioned demonstration path `NOT IMPLEMENTED`. | A native demonstration of extensibility. Through run `NOT RUN`. |

[Plan profiles](../../../../../internal/aprime/plan/plan.go#L15) · [Plan profile test](../../../../../internal/aprime/plan/plan_test.go#L58) · [Profiling in Release Authorization](../../../../../internal/aprime/application/releaseauth/service.go#L283) · [SQL admission](../../../../../sql/operationstore/007_plan_admission.sql) · [Evidence of a direct_mtls worker](../HANDOFF-DISPATCH-CONTINUITY-RESTORE-DOCKER-2026-11-12.en.md)

<a id="где-закреплён-маршрут"></a>

## Where the route is fixed

- Release authorization verifies signature and compares `transportProfile`, domain, principal, `ClientRequestID`, initial revision, digest image and specification, cluster identity, namespace, Deployment, container and expected UID. Input intent is held in an authenticated context. Comparison of signed release claims remains a separate check. [Reconciliation of claims](../../../../../internal/aprime/application/releaseauth/service.go#L244)
- When sending, the actual capability session is assigned to context, policy, lease/epoch, plan, action, precondition and capture pin. In SQL and Go, the protected Create only accepts `direct_mtls`. The session includes ID, digest, credential digest, endpoint digest, leaf SPKI, profile and cluster identity. [SQL dispatch](../../../../../sql/operationstore/015_executor_dispatch.sql#L222) · [Session and Transport](../../../../../internal/aprime/application/executor/service.go#L51) · [Context check of PEP](../../../../../internal/aprime/application/executor/service.go#L328)
- The `kubesession.Capture` and `kubemutate.Creator` use the HTTPS endpoint with a IP certificate. `kubemutate` creates limited transport without ambient proxy and automatic transitions. A separate `kubeobserve.Reader` performs accurate fresh HTTPS GET with its Observe credentials. `securetls` requires a TLS 1.3, checks the CA, name and leaf SPKI server, and downloads a separate client certificate with a key. [Capture](../../../../../internal/aprime/adapters/kubesession/session.go#L48) · [Create](../../../../../internal/aprime/adapters/kubemutate/create.go#L144) · [Observe](../../../../../internal/aprime/adapters/kubeobserve/reader.go#L41) · [TLS](../../../../../internal/aprime/adapters/securetls/config.go#L78)

<a id="точки-будущего-подключения"></a>

## Future Connection Points

The introduction of a new route is a separate vertical section. Use consumer-owned `executor.Transport.Send` for MutateOwned and boundary `kubeobserve` for independent Observe. Implement in `bootstrap/executor` for v2/proxy and in `bootstrap/observation` for the corresponding Observe. SOCKS/SAM, DNS-choice, dial, TLS and read settings remain in adapters and composition root. Domain/application get typed profile and pinned session without network I/O. [Executor v2](../../../../../internal/aprime/bootstrap/executor/v2.go#L47) · [Proxy](../../../../../internal/aprime/bootstrap/executor/proxy.go#L65) · [Observe composition](../../../../../internal/aprime/bootstrap/observation/run.go#L31) · [Accepted dependencies](../ADR-2026-10-22-PACKAGE-LAYOUT.en.md)

For Tor, the proposed registration links the exact SOCKS endpoint to a single FQDN and the target service port. The name is passed to the proxy in `CONNECT` as a domain name, without the system DNS on the Lab side. TLS checks for the exact name, CA and SPKI. MutateOwned and Observe use different synthetic client IDs. For I2P, the proposed registration pins SAM endpoint, version STREAM, full bytes of proprietary Destination, expected TLS-name and SPKI. In the test, `STREAM CONNECT` receives a registered Destination. The name `.b32.i2p` is for identity, and the path is for Destination. [Sheet Tor SOCKS](https://spec.torproject.org/socks-extensions.html) · [SAM STREAM CONNECT](https://i2p.net/en/docs/api/samv3/#sam-virtual-streams-connect)

Existing SQL, PEP and captures checks must only allow a qualified `profile + scope + session + target` bundle after the contract is accepted. The adapter calls `Claim` once, and PEP rechecks the authority after TLS and before writing HTTP. The independent journal Use and the closing conditions upon restoration remain part of the solution. A discrepancy in the route, session, date or purpose means rejection. After a possible shipment, the marker and uncertainty remain, and the reconciliation goes through Witness. Redirect, proxy from the environment, repeating and switching to another profile are prohibited. HTTP 201 is a transport receipt. The outcome is confirmed by a separate observation and signed envelope under the current contract. [Single-use authorization](../../../../../internal/aprime/application/executor/service.go#L140) · [Attestation ADR](../ADR-2026-09-29-ATTESTATION-INTEROP.en.md)

Including Tor in permitted claims does not in itself add a runway. I2P requires a separately agreed demonstration profile. For both implementations, signatures and schema rules qualify in an explicit version of the protocol.

<a id="реализация-транспорта-tor-после-инвентаризации"></a>

## Implementation of Tor transport after inventory

`kubesession.CaptureTorExit` defines the canonical HTTPS origin with the exact DNS name and the numerical address SOCKS. For the new session, `EndpointDigest` has the form of `sha256:<hex>` from UTF-8 string `"aprime/tor-exit-route/v1\n" + origin + "\n" + socksAddress`. CA and the customer certificate are read once. The name TLS, SPKI and digest of the client certificate are checked against the fixed session.

`kubemutate.NewTorExitTLS` accepts this session and the current authority for Precise Create v2. The adapter sends one SOCKS5 CONNECT with a domain name and executes TLS 1.3 with a client certificate over the same stream. A dedicated SOCKS listener without SOCKS authentication is required. PEP and authority are retested after TLS before POST. The result contains HTTP status and SHA-256 response.

<a id="executor-v2-dispatch-proxy-и-sql"></a>

## Executor v2, dispatch-proxy and SQL

For Tor, both CLI, `aprime-executor-v2`, and `aprime-dispatch-proxy` take on the trusted configuration of `aprime-dispatch-proxy/v3`. In its `Executor.Session`, `Profile: tor_exit_tls` is fixed. The `Executor.Kubernetes.Endpoint` and `Executor.Kubernetes.SOCKSAddress` fields specify HTTPS origin and SOCKS numerical address, respectively. Registration with the Dispatch Authority includes a full team session. The Create has an independent fence, anchor and continuity registry. The `aprime-executor/v2` and the proxy v1/v2 allow only direct routes.

1. Apply [migration of 032](../../../../../sql/operationstore/032_tor_exit_dispatch.sql) after 031. For authorized intent `tor_exit_tls`, the coordinator calls `issue_admitted_session` for worker and transmits the digest Tor route to `config_digest`.
2. Call the same coordinator for `pipeline_api.pin_tor_dispatch_session(session_id, credential_digest, route_digest)`. digest identity is calculated from the DER client certificate. SQL compares live scoped session, LOGIN/OID, intent profile and issued digest route. Accurate repetition of fixing is permissible.
3. Use the obtained `Session.EndpointDigest` in the `spec.target.endpointDigest` field signed qualification and in the trusted `ExpectedPlatform.Target.EndpointDigest`. Keep the reference to the registered cluster and SPKI, the exact namespace, Deployment, container, image and owner. When booking, writing a token, consuming and checking after TLS, SQL reassembles the same command. For Tor, a frozen `aprime/deployment-template-bytes/v2` profile authorization is required.

Both CLI loading tests are performed before connecting to the database. Transport tests use SOCKS and TLS on `net.Pipe` with synthetic PKI. Applications of 032 in PostgreSQL and end-to-end Tor have the status of `NOT RUN`.

<a id="observationwitness-для-квалифицированного-pod"></a>

## ObservationWitness for qualified Pod

`aprime-pod-witness` uses the same qualified HTTPS origin and numerical SOCKS listener as Create. In the `aprime-pod-process/v1` configuration of Witness, specify `Kubernetes.Profile = tor_exit_tls`, `Kubernetes.Endpoint`, `Kubernetes.SOCKSAddress` and `Kubernetes.ObserveSession` with fields `ID`, `Digest`, `CredentialDigest`. In `Kubernetes.TLS`, specify a separate Observe client certificate with read-only Kubernetes RBAC and its key. The LOGIN OperationStore and the Witness signature key remain separate. `Scope.EndpointDigest` and the signed qualification are assigned the same route digest as for Create.

1. Apply [migration of 033](../../../../../sql/operationstore/033_tor_pod_observation.sql) after 032. Within the same scope, register LOGIN Witness with purpose `observer` in admission and as `witness` with its signature key in `pod_principals`.
2. The coordinator gives this LOGIN a separate session via `issue_admitted_session` for the same intent and revision. `config_digest` transmits `sha256:<hex>` from UTF-8 string `"aprime/tor-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`. `credentialDigest` is calculated from the DER certificate of the Observe client.
3. After the dispatch, the controller calls `issue_tor_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`. The session should cover the challenge window and serve one round. The trusted Witness configuration captures the returned `ObserveSession` and checks it every step of the way. A new session is required for a new round.

Each of the eight GET counted uses one fresh SOCKS5 CONNECT with a domain name and TLS 1.3 on the same connection. Witness checks CA, name and SPKI, certificate terms and challenge window. A route failure or someone else's TLS results in a fee refusal without a signature. Fixing and signing the outcome re-build the digest route from the same round. The format of the signed Pod challenge remains `aprime-pod-observation/v1`.

Offline checks use synthetic SOCKS/mTLS on `net.Pipe` and signed fixture Pod. The application of 033 in PostgreSQL and the through run through Tor have the status of `NOT RUN`.

To deliver revocation via Tor, use [fastened feed and run-next](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md#доставка-снимка-доверия-v2-через-tor). The feed route is set separately from Kubernetes origin. The complete order after reinstallation is described in [Tor acceptance scenarios](TOR-END-TO-END.en.md).

<a id="транспорт-i2p_destination_tls"></a>

## Transport `i2p_destination_tls`

`i2proute.Capture` anchors the numerical SAM endpoint, the full public Destination in the canonical I2P Base64 with padding, the server SPKI, CA and DER client certificate. The name TLS is calculated as lowercase Base32 without padding from SHA-256 binary Destination with the suffix `.b32.i2p`. The HTTPS target uses the 443 port. The TLS backend port itself is set by the target router’s tunnel.

`RouteDigest` is computed as `sha256:<hex>` from UTF-8 rows of fields separated by LF without the final LF:

~~~text
aprime/i2p-destination-route/v1
3.1
<SAM IP:port>
<полный канонический Destination>
<вычисленное TLS-имя>
<sha256:hex серверного SPKI>
~~~

`Route.DialTLSContext` opens a temporary STREAM session SAM 3.1. A second connection with the same SAM endpoint sends exactly one `STREAM CONNECT` with a fixed Destination. After a successful response, TLS 1.3 is installed on the same stream with chain, name, time and SPKI check. Closing the control socket completes the flow. SAM faulty responses and TLS errors result in connection failure.

SAM and TLS tests use `net.Pipe` and synthetic PKI. Compatible with live `i2pd` has the status of `NOT RUN`.

<a id="executor-v2-и-dispatch-proxy-для-i2p"></a>

### Executor v2 and dispatch proxy for I2P

Both CLI receive I2P in a trusted `aprime-dispatch-proxy/v3` configuration with an independent continuity registry. `Executor.Session.Profile` and signed `transportProfile` must be `i2p_destination_tls`. `Executor.Kubernetes.Endpoint` has the form of `https://<вычисленное .b32.i2p-имя>`. `SAMAddress` and `Destination` set the SAM endpoint numerical and the full public Destination.

1. Apply [migration of 034](../../../../../sql/operationstore/034_i2p_dispatch.sql) after 033. For intent with the `aprime/deployment-template-bytes/v2` template, the coordinator issues a worker session via `issue_admitted_session` with `config_digest` equal to digest of the I2P route.
2. Call the same coordinator for `pipeline_api.pin_i2p_dispatch_session(session_id, credential_digest, route_digest)`. `credential_digest` is calculated from the DER client certificate. Accurate repetition is allowed, a conflicting pin leads to failure.
3. Use the `route_digest` in the `Session.EndpointDigest` and `spec.target.endpointDigest` signed qualification. The session, trusted configuration and qualifications compare the same route and SPKI. Authorization associates the profile with the exact intent and pattern.

Executor calls the existing PEP and checks the current policy after TLS before a single POST. The total limit of Executor v2 is 30 seconds, including SAM, TLS and pre-write checks. Offline test environment with synthetic SAM confirms one Create and a failure to HTTP when changing policy or refusing continuity gate. Application of 034 in PostgreSQL and through run - `NOT RUN`.

<a id="независимый-observationwitness-для-i2p"></a>

### Independent ObservationWitness for I2P

In the `aprime-pod-process/v1` configuration, specify `Kubernetes.Profile = i2p_destination_tls`, `Endpoint`, `SAMAddress`, `Destination` and `ObserveSession`. TLS settings contain a separate Observe client certificate with read-only RBAC and its key. The name, CA, server-side SPKI and `Scope.EndpointDigest` all fit the same qualified purpose as for Create.

1. Apply [migration of 035](../../../../../sql/operationstore/035_i2p_pod_observation.sql) after 034. Register LOGIN Witness with purpose `observer` in admission and `witness` with a separate signature key in `pod_principals`.
2. For the same intent and revision, the coordinator issues a LOGIN Observe session. `config_digest` transmits `sha256:<hex>` from UTF-8 string `"aprime/i2p-observe-session/v1\n" + routeDigest + "\n" + credentialDigest`. digest certificate is calculated from the DER certificate Observe.
3. After the dispatch, the controller calls `issue_i2p_pod_observation(requestID, attemptID, resourceID, witnessKeyID, ttlMillis, sessionID, credentialDigest)`. The life of the Observe session covers the challenge window. The session shall be assigned to one round. Returned `ObserveSession` is fixed in a trusted Witness configuration.

Witness checks the pin at claim, after each contact is written off and before sending a signature. Each of the eight GET runs in a fresh SAM/TLS- stream within a challenge. The client’s certificate and the verified server chain are checked by primary hours. Switching the route or session interrupts the collection. The existing signed `aprime-pod-observation/v1` cements the route and exact target. The application of 035 in PostgreSQL and the through run through live `i2pd` have the status of `NOT RUN`.

<a id="выпуск-и-независимая-проверка-v2-outcome-для-i2p"></a>

### v2 Outcome Release and Independent Verification for I2P

When v2 is released, the retained request and terminal context are fixed to `i2p_destination_tls`. Reading proof for freeze and signing uses a fixed digest route from 033/035. This digest connects `target.endpointDigest` with signed Witness and qualification, as well as the scope of the outcome authority. The signer checks the evidence under the locks and signs DSSE PAE of frozen bytes.

`aprime-pod-outcome-verify` uses independently stored request, exact goal area and public roots for outcome, Witness and qualification. Verification checks the profile in both contexts, the signed route and SPKI. The offline test transmits CLI the exact envelope released with the synthetic signature P-256. Substitution of the profile, route or signed proof of Witness results in rejection. Offline acceptance confirms trust at the time of snapshot. Through run with PostgreSQL, KMS and live `i2pd` has the status of `NOT RUN`.

To deliver revocation to an independent consumer, set up [Publish, relay and run-next via SAM/TLS](../../../../../handoff/APRIME-V2-DELIVERY-DISPATCH.en.md#доставка-снимка-доверия-v2-через-i2p). The feed route is fixed separately from the Kubernetes route.

[Source document](../../../../../handoff/TRANSPORT-LAB-2026-11-12/A-PRIME.md)
