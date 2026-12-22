# Local mTLS and SPKI-pinning laboratory

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../../../README.en.md) · [Module directory](../../../../docs/wiki/modules.en.md)

The driver chooses a client and server, varies the server key while keeping the name and CA, and collects proxy and HTTPS observations. The NeGNU SHUE client also records pin refusal.

Use one fixture service, name and CA. Expect one GET in both `enrolled` and `other_key_control`. Change the pin relationship in `other_key` while holding the other conditions fixed. `no_reader` omits the reader credential. Expect zero GETs and zero HTTP bytes in the last two cases. Record accepted TCP, parsed CONNECT and the client failure reason in each case. `no_reader` uses curl even with the NeGNU SHUE profile.

**How to interpret the result**

Zero GETs can follow an accepted TCP connection and SOCKS CONNECT. Inspect the actual counters, client and refusal reason for each case.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [run.py · main](run.py#L542)

Check or fixture · [aprime_client.go](aprime_client.go)

[Definitions](../../../../docs/wiki/entities.en.md#feed) · [Algorithm](../../../../docs/wiki/workflows.en.md#delivery) · [Cryptography and image admission](../../../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This profile requires Linux, Python, curl and OpenSSL. Read the actual client, exit code and server GET count in each record.

```sh
python3 -I -B scripts/security/testdata/spki-lab/run.py
```

<a id="record"></a>

<a id="локальная-проверка-mtls-и-spki"></a>

## Local mTLS and SPKI verification

In the `other_key` experience, the NeGNU SHUE driver records the pinned key client validation call in `client_trace.server_pin_refusals`. It takes exactly one SPKI failure to succeed. A snapshot client without this diagnosis can show a `Fetch` failure with an empty HTTP and get a `missing_server_pin_refusal`. Curl reports a fixing error with the 90 code. Both servers count the full GET over a stream of decrypted bytes, including two headers in a single TLS record.

From the NeGNU SHUE root, run one of two profiles.

~~~sh
python3 -I -B scripts/security/testdata/spki-lab/run.py
python3 -I -B scripts/security/testdata/spki-lab/run.py --server rust --aprime .
~~~

The first profile uses the Python server and curl. The second is the NeGNU SHUE client and the Rust server. In both profiles, `no_reader` runs curl without a certificate, while `tls_version_control` runs curl with a valid certificate and TLS 1.2 against the TLS 1.3 server. Two more NeGNU SHUE experiences test future and expired local certificates through a standard `PodFeedConfig.Open`. `--server` and `--aprime` can be set separately.

For the first profile, you need Python 3.9+, OpenSSL 3 and curl with TLS 1.2 and 1.3, SOCKS5 and SPKI verification. For the second, you also need Go, compatible with the root `go.mod`, Cargo, rustc and system headers OpenSSL. Cargo uses `build --locked`. For offline build, prepare the dependencies from `Cargo.lock` in advance. System OpenSSL can be specified via pkg-config or `OPENSSL_INCLUDE_DIR` and `OPENSSL_LIB_DIR`. The Go driver is temporarily compiled inside the selected module with `-mod=readonly`.

All trials of a single launch use one SOCKS port to `127.0.0.1`, one destination address to `feed.fixture.test:443`, and one path. The proxy disassembles CONNECT and transmits the received socket to the local TLS server. In JSON, the proxy address, URL, is fixed and configured on the SPKI server. The A and B certificates issued a common CA for one name. The client with pin A accepts A and rejects B. When a client switches to pin B, the same server B receives one GET. In positive control, the client checks the entire body of the response.

Each line of JSON indicates the client, server, step, client code, complete SOCKS CONNECT, received TCP connections and HTTP server readings. The `tls_reason` field contains the reason for failure received by the server when shaking hands. `no_reader` requires `client_certificate_missing`, and `tls_version_control` requires `protocol_version`. Another or unknown cause gives `unexpected_tls_reason` even at zero HTTP bytes. test environment returns 1 if at least one experience diverges from expectation. In NeGNU SHUE mode, Go tracing covers `Open` and `Fetch` network calls. In curl mode, the `client_trace` field is equal to `null`. [Counters, queue and repetition at the initial revision](../../../../docs/security-local.en.md) · [Historical records before adding cause TLS](reference-output.jsonl)
