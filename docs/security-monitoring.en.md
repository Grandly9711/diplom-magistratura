# NeGNU SHUE Regular Report on Dependencies and Network Declarations

<details>
<summary>In other languages</summary>

[Русский](security-monitoring.md) · **English** · [简体中文](security-monitoring.zh-CN.md)

</details>

<a id="регулярный-отчёт-a-о-зависимостях-и-сетевых-декларациях"></a>

Verification is for Linux. In GitHub Actions, it runs daily in 04:17 UTC after adding workflow to the main branch of the repository with Actions enabled. Manual launch is available. On a one-time artist, you need Go from `go.mod`, govulncheck 1.9.0, cargo-audit 0.23.0 and Python with PyYAML. Versions and wheel checksums for x86-64 are set in the repository. [Workflow](../.github/workflows/security-report.yml) · [Dependencies of Python](../scripts/security/review-requirements.txt)

For local repeat, put the official KEV directory in a JSON file, specify its path to `kev`, and select a new output directory inside `tmp/`. The commands are designed for a prepared disposable container.

```sh
python3 -I -B scripts/security/test_review_posture.py
python3 -I -B scripts/security/review_posture.py --kev "$kev" --output tmp/review-01
```

To work with saved databases, transfer `--go-db DIR` and `--rust-db DIR`. For Rust, you need a local Git directory called RustSec. Markdown publishes total numbers, `report.json` - revision, date and fingerprint KEV, goals, sources, priorities, changes in declarations and errors. The original scanner reports are kept nearby. In case of local changes, the revision indicates the base commit of the working tree. [Catalogue KEV](https://github.com/cisagov/kev-data) · [Base Go](https://go.dev/doc/security/vuln/database) · [RustSec](https://rustsec.org/advisory-database/)

| Observation | How to read the result |
|---|---|
| Go | The root module and modules under `cmd`, `internal`, `conformance` are checked. The program takes into account the events of finding. One OSV reference object in the stream is not enough. For each match, it is indicated whether a module, packet import, or function call has been detected. |
| Rust | Versions are checked in Cargo.lock files under `scripts`. For the current lab, these are test environment dependencies. The original JSON cargo-audit also contains warnings. |
| Priority | Matching with KEV to call Go or dependency in Cargo.lock gets `urgent`. For the remaining Rust-related challenges and fixed `patch-review` status. To match with KEV only at the module or import level, an achievability test is required. |
| Kubernetes | The report reads Service declarations, routes, gateways and Pod network references from the original `k8s/` files. A new potential entry point or the removal of a previously agreed entry point is different from the baseline. When agreed upon, update the baseline through a regular review. [Baseline](../scripts/security/expected-exposure.json) |
| Delivery profiles | Additionally, host networking mode and port publishing in Compose are taken into account, as well as ListenStream/ListenDatagram ads in systemd socket. In the baseline, there are six Compose test services with host networking and the address of the 192.0.2.44:443 documentary example. Linking to a host’s network space does not, by itself, establish that the service is listening from the outside. |
| External accessibility | The `external_reachability` field has the value of `unmeasured`. Confirmation requires deployed system data, including DNS, balancers, access rules, cloud databases and storage. The report reads the original manifestos. Effective settings after external overlays and admission are checked separately. |

0 means completed verification without requiring matches and changes in network declarations. The 1 code indicates that a baseline has been found or changed. The 2 code indicates incomplete data. The mistake of preparation of the performer is visible in the journal Actions. The artifacts of the inspection are stored 30 days. This periodic check includes Go/Rust dependencies, manifests and network declarations of delivery profiles. The package composition of images and versions of plugins of the current Jenkins have a separate verification cycle.
