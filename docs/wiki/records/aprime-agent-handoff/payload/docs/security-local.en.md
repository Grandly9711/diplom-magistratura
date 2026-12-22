# Local security checks for A′

<details>
<summary>In other languages</summary>

[Русский](security-local.ru.md) · **English** · [简体中文](security-local.zh-CN.md)

</details>

<a id="локальные-проверки-безопасности-a"></a>

Select a check on the question you want to answer. The instructions below are executed from the root A′. Python 3.9+ is enough for the kit scripts, Python 3.12+ is needed for the regular verification of the repository.

| Question | Verification | What to watch as a result |
|---|---|---|
| Does the HTTP client send a request to the server with a different key? | Local test environment SOCKS5, TLS 1.3, mTLS and SPKI | `client`, `server`, `http_bytes` and `gets` on the server side for each experience |
| What version of the catalog did my node see at that moment? | Comparison of two saved consensus Tor | Document type, `valid-after`, freshness at the time of observation and hash of signed bytes |
| Does the Go build contain code affected by a known vulnerability? | `govulncheck` from the catalogue of the corresponding Go module | Vulnerability Identifier, Call Chain, and Build Conditions in Original Report |
| What are the known vulnerabilities of Rust-test environment? | `cargo audit` on his `Cargo.lock` | Packet version, RustSec record and corrected version if published |
| What settings in the manifestos need to be analyzed? | Kubescape, profile `nsa`, catalogue `k8s/` | A rule, a specific resource and a list of rules for which there is not enough data in files |

<a id="идентификация-tls-сервера"></a>

## Identification of the TLS server

~~~sh
python3 -I -B scripts/security/testdata/spki-lab/run.py
~~~

You will need a OpenSSL 3 and a curl with TLS 1.3, SOCKS5 and SPKI pinning. Certificates are being recreated. The client connects to `127.0.0.1` on a temporary port. In `enrolled` and `other_key_control`, the server receives one GET each. In `other_key`, it presents a valid certificate from the same CA in the same name, but with a different key. With expected failure `http_bytes=0` and `gets=0`. The `no_reader` experience checks for server failure in the absence of a client certificate.

To launch with a real one. Go- client. A′ add `--aprime .`. For a Rust server, add `--server rust`. These parameters can be combined. You’ll need Go from `go.mod`, Cargo, a Rust compiler, pkg-config, and OpenSSL headers for relevant profiles. The Rust build uses a fixed `Cargo.lock`. In combination A′ /Rust, the first three requests are performed by the A′ client, and the lack of a certificate simulates the curl. [Details of test environment](../../../../../../aprime-agent-handoff/payload/scripts/security/testdata/spki-lab/README.md)

<a id="отказ-локального-шлюза"></a>

### Local gateway failure

~~~sh
go test -count=1 -v -run '^TestTorOutcomePublicationRelayAndRunNext$' ./conformance/podobservation
~~~

This test from the repository simulates, among other things, a SOCKS gateway failure. It counts gateway connections, direct connections and DNS events. From the log of a particular subtest, you can check whether the attempt ended with the expected failure without circumventing the route. Separate measurements will be required to estimate service recovery time. [Delivery test via Tor](../../../../../../conformance/podobservation/tor_delivery_test.go)

<a id="сравнение-каталогов-tor"></a>

## Comparison of Tor catalogues

~~~sh
python3 -I -B scripts/security/tor_consensus_diff.py --demo
python3 -I -B scripts/security/tor_consensus_diff.py reference.consensus client.consensus --at 2025-01-01T12:15:00Z
~~~

In the second command, replace the names with two unpacked files that have been verified on your Tor clients, and the time at the actual moment of observation. The first copy serves as a control. A period divergence of `-3600` seconds means that the client’s copy has `valid-after` an hour earlier. The `0` code allows for different periods. The `1` code means that the documents have the same type and `valid-after`, but the signed content differs. The `2` code indicates incompatible types or login errors. For different types, the utility gives JSON, for reading error or parsing - a message in the stderr.

The utility works with `ns` and `microdesc` files and leaves `authority_signatures_verified=false`. Independent observations are required to determine whether a customer is isolated, route control or cause of delay. Neither the lag for one period, nor the coincidence of two copies separately, such a conclusion is not allowed to justify. [consensus Tor format](https://spec.torproject.org/dir-spec/consensus-formats.html)

<a id="сканирование-исходников-зависимостей-и-манифестов"></a>

## Scanning Sources, Dependencies and Manifestations

~~~sh
python3 -I -B scripts/security/scan_local.py all --plan
python3 -I -B scripts/security/scan_local.py all --output tmp/security-scan-01
~~~

Instead of `all`, you can choose `go`, `rust` or `k8s`. For each launch, enter a new directory under `tmp/` or outside checkout. `--plan` prints commands and missing premises. The wrapper uses already installed tools. Updating the Go and RustSec databases and obtaining the Kubescape policies may require the network. For isolated test environment, prepare dependencies and bases in advance and write down their date.

| Profile | What's running | Files. |
|---|---|---|
| `go` | `govulncheck ./...` at the root, then `govulncheck -test ./...` separately in each `conformance/*/go.mod`. Go workspace disabled for these teams | `go-root.txt` and `go-<модуль>.txt` |
| `rust` | `cargo audit --file <путь-к-Cargo.lock> --json` for `scripts/security/testdata/spki-lab/` | `rust.json` |
| `k8s` | `kubescape scan framework nsa <путь-к-k8s> --keep-local --format json --output <файл>` for local manifestos. The clear path and the empty kubeconfig are indicated. | `kubescape.json` |

For `go`, install the Go version of the project and the `govulncheck` version fixed in the current `.github/workflows/ci.yml`. For `rust`, you need Cargo, a `cargo-audit` subcommand, and a lock file for the build you’re checking. `k8s` requires a Kubescape CLI with flags from the table. Official directories describe the setup and settings for the selected version. [govulncheck](https://pkg.go.dev/golang.org/x/vuln/cmd/govulncheck) · [cargo-audit](https://github.com/rustsec/rustsec/tree/main/cargo-audit) · [Kubescape CLI](https://github.com/kubescape/kubescape/blob/master/docs/cli-reference.md)

`summary.json` saves the command, work directory, completion code and log names. `complete=true` means that the wrapper has processed all selected profiles. `REPORTED` requires a 0 code and a non-empty report, while the syntax is also checked for JSON. `NONZERO` saves the source code of the scanner. Look at the report and stderr to distinguish the find from the launch error. `NOT_RUN` lists the missing premises, `ERROR` fixes the execution or report error. The wrapper returns `2` at `NOT_RUN` or `ERROR`, otherwise `1` at `NONZERO`, otherwise `0`. When parsing Kubernetes, note the applicable rules, dips, and omissions, even with 0. Templates and information about the working cluster may require a separate check. [Verification of local manifestos](https://kubescape.io/docs/scanning/)

<a id="воспроизводимость"></a>

## Reproducibility

~~~sh
python3 -I -B scripts/security/test_security_tools.py
~~~

Tests run public entry points with synthetic Tor documents and temporary replacements of scanner executable files. They check the selection of targets, work with exit codes and save reports. For a real-world project report, write down Git revisions, versions of actual clients and scanners, the date of rule databases, and links to raw logs. Note separately the tests on loopback, comparison of saved data and results of real scanners.

[Source document](../../../../../../aprime-agent-handoff/payload/docs/security-local.md)
