# Archived server-key pinning laboratory

<details>
<summary>In other languages</summary>

[Русский](spki-bundle.md) · **English** · [简体中文](spki-bundle.zh-CN.md)

</details>

[Overview](../../../README.en.md) · [Module directory](../modules.en.md)

The lab presents two certificates for one name from a trusted CA. The server key changes, and the handler records decrypted HTTP bytes.

**How to interpret the result**

The archive documents an earlier SOCKS counter. For refusal before connecting use the current lab and inspect the client exit status.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [run.py · main](../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/run.py#L248)

Check or fixture · [aprime_client.go](../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/aprime_client.go)

[Definitions](../entities.en.md#feed) · [Algorithm](../workflows.en.md#delivery) · [Cryptography and image admission](../cryptography.en.md)

[Primary record](../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/README.md)

<a id="record"></a>

<a id="локальный-тест-mtls-и-spki-для-a"></a>

## mTLS and SPKI local test for A′

test environment checks whether the HTTP client will send a request if the server presents a valid certificate to the correct name from a trusted CA, but with a different public key. The client response and the number of decrypted HTTP bytes on the server side are checked separately.

<a id="контрольный-прогон"></a>

### Control run

Linux requires Python 3.9 or later, OpenSSL 3 and curl with support for TLS 1.3, SOCKS5 and SPKI validation. Unpack the archive, go to the directory with this README and execute

~~~sh
python3 run.py
~~~

This mode uses a curl and TLS test server from the standard Python library. Each line of output is JSON with the result of one experience. The 0 completion code means that all four conditions are met. The reference-output.jsonl file contains the result of such a run.

| Experience | server certificate | Expected key from the client | Expected result |
|---|---|---|---|
| enrolled | A | A | One GET and a Control Body Response |
| other_key | B | A | Customer Failure, Zero bytes HTTP |
| other_key_control | B | B | One GET. This confirms the performance of B. |
| no_reader | A | A | The client does not have reader certificate, the server rejects mTLS to HTTP |

<a id="клиент-a-и-сервер-на-rust"></a>

### A′ client and server on Rust

The next command runs the same experience with a standard client from A′. You need current Rust and Cargo, pkg-config, OpenSSL headers, and Go 1.26 or later for the d15004d3 project version. Dependencies should be available in cache or through configured packet registries. Move the path to unpacked project with go.mod.

~~~sh
python3 run.py --server rust --aprime /path/to/diplom-magistr-main
~~~

Parameters are independent. One `--server rust` uses a Rust server and a curl. One `--aprime /path/to/diplom-magistr-main` client uses a A′ client and a Python server. In A′ mode, the first three experiences invoke `PodFeedConfig.Open` and `Client.Fetch` profile `tor_exit_tls`. The latest experience is always performed by a curl, which may not present a customer certificate. Each line contains the name of the actual client and server.

The Rust profile uses `Cargo.lock` next to `Cargo.toml`. If you are integrating this kit for the first time and the file is not yet available, run `cargo generate-lockfile` in the test environment directory and include the result in the change. test environment copies this file to a temporary directory and calls `cargo build --locked`. The dependency audit reads the same file.

<a id="как-устроен-опыт"></a>

### How the experience works

* Certificates and keys are created anew in the temporary directory. OpenSSL separately checks the chain, purpose and name of both server certificates. A and B have different keys, the same name as `feed.fixture.test` and one CA. fingerprint is calculated from the DER representation of SPKI.
* All four connections go to one automatically selected `127.0.0.1` port. The SOCKS5 simulator accepts only the `feed.fixture.test` name and the 443 port. TLS starts on the same socket. External DNS and public network Tor are not available on the route.
* In Rust mode, the received socket enters the process for standard input. TLS 1.3 and reader certificate chain verification is performed by OpenSSL. Server observation is recorded in a separate channel of standard output. The `http_bytes` field contains the number of decrypted query bytes. The `gets` counter is enlarged after receiving the expected GET header. With any other request, the experience ends in error.
* For the first pair of A/A and B/A, the address, route expected by SPKI, reader ID and query path are unchanged. In the third experiment, a pin B is clearly chosen. Each experience opens up a new connection. A′ has a common fault code, Fetch, so the cause is isolated by comparing three experiments. The curl code 90 is further checked for SPKI mismatch.
* To assemble the driver inside the provided Go module, a separate directory is temporarily created, which is deleted when exited. The driver source is in `aprime_client.go`, the Rust server is in `src/main.rs`. The server’s successful response is a synthetic JSON. The experience ends with reading HTTP and does not affect the queue, acceptance of a signed publication, PostgreSQL or Kubernetes.

<a id="статус-проверки-при-подготовке"></a>

### Status of verification in preparation

In the attached control log, the actual participants are curl and Python. If the SPKI was incorrect, the curl ended with the 90 code and the server read zero bytes of HTTP. With SPKI, each of the two certificates yielded a successful GET. The sensitivity of test environment was tested separately: when a negative scenario was deliberately substituted with a matching fingerprint, the server saw GET and the script ended in error. Build Rust and run the A′ client requires a separate run on a machine with the appropriate compilers.
