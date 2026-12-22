# Archived transport-lab evidence

<details>
<summary>In other languages</summary>

[Русский](bundle-verification.md) · **English** · [简体中文](bundle-verification.zh-CN.md)

</details>

[Overview](../../../README.en.md) · [Module directory](../modules.en.md)

The records preserve participants, tool versions and observations from a local run against snapshot d15004d3. Each JSONL row describes one scenario.

**How to interpret the result**

Check the recorded client, server and tool availability. A wrapper test and a scanner report establish different properties.

**Objects and fields**

| Element | How to read it |
|---|---|
| Stream and recipient | Purpose and stream ID identify the expected publication. The reader profile determines its permitted route and credentials independently. |
| Observation point | A connection is observed by the client or proxy, an HTTP request by the server handler, and adoption by the consumer. Record observer and time for each measurement. |

Implementation · [mtls-loopback.jsonl](../../../aprime-agent-handoff/verification/mtls-loopback.jsonl)

Check or fixture · [scanners-availability.json](../../../aprime-agent-handoff/verification/scanners-availability.json)

[Definitions](../entities.en.md#feed) · [Algorithm](../workflows.en.md#delivery) · [Cryptography and image admission](../cryptography.en.md)

[Primary record](../../../aprime-agent-handoff/verification/README.md)

<a id="record"></a>

<a id="что-проверено-при-сборке-комплекта"></a>

## What is checked during the assembly of the kit

20 November 2026. The checks are performed in a one-time copy of the original snapshot `d15004d3c2e0077ca194351bf67e151c239f0911` superimposed with `payload/` and applied with `README.patch`. The environments are Linux, Python 3.12.14, curl 8.14.1, OpenSSL 3.5.7 and Git 2.56.1.

| Verification | Result | Evidence |
|---|---|---|
| Python regression tests | Passed 11 tests. The Tor synthetic files cover changing flags, individually changing the signature section, an hour’s lag, incompatible types, and a file break. Scanner tests use temporary commands | [Journal of tests](../../../aprime-agent-handoff/verification/python-tests.txt) |
| mTLS and SPKI, curl client, Python server | Passed the 4 experience. The number GET in the order of `enrolled`, `other_key`, `other_key_control`, `no_reader` was 1, 0, 1, 0. When the SPKI curl mismatch returned 90, the server received 0 bytes HTTP. | [JSONL](../../../aprime-agent-handoff/verification/mtls-loopback.jsonl) |
| Built-in example of Tor | `different_periods`, a copy of the client is exactly 3600 seconds behind. Synthetic inputs | [JSON](../../../aprime-agent-handoff/verification/tor-demo.json) |
| Root README | `git apply --check`, application and reverse check of the patch have passed. Relative references to root README and new guidance resolved in unpacked tree | [Patch](../../../aprime-agent-handoff/README.patch) |
| Starting a scan in this environment | The wrapper listed the root module and five nested, Rust and Kubernetes. For all eight purposes, `NOT_RUN` was returned, the common code for 2. There are no real results on vulnerabilities and policies in this run | [Wrapping summary](../../../aprime-agent-handoff/verification/scanners-availability.json) |
| A′ /Rust Profile and Repository Verification | Delayed to a medium with compilers Go and Rust. The original archive lacks `Cargo.lock` test environment and Git history to verify `45512a8` | [Reception teams.](../../../aprime-agent-handoff/AGENT_PROMPT.md) |

In the wrapping summary, the absolute path to the temporary copy is replaced by `<repo>`. There are no `govulncheck`, Cargo, `cargo-audit` and Kubescape in the training environment. The command named `go` is not a compiler of Go. Before starting the Rust profile, you need to get a real `Cargo.lock` for the attached `Cargo.toml` as specified in the prompt.

<a id="происхождение-материалов"></a>

### Origin of materials

- `baseline/diplom-magistr-main.zip` is the original archive without repackaging. Its SHA-256 is equal to `1340104097b12e92c4d8d739af6b9a71e59a4db4729fa643108290855b3cead8`. This identifier refers to the archive, Git-revision is given above.
- `context/original-spki-lab.zip` contains six original test environment files. In `payload/`, the `run.py` and its `README.md` have been modified to build with a fixed lock file. `reference-output.jsonl` is saved as the previous run. The result of the kit assembly is in this folder.
- `tor_consensus_diff.py` and `context/original-handoff.md` are transmitted with the original content. Individual hashes s of all materials are found in [SHA256SUMS](../../../aprime-agent-handoff/SHA256SUMS).
