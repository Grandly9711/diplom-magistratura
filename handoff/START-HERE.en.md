# Start of local development of A′

<details>
<summary>In other languages</summary>

[Русский](START-HERE.md) · **English** · [简体中文](START-HERE.zh-CN.md)

</details>

<a id="начало-локальной-разработки-a"></a>

snapshot: 29.09.2026. This is the **full-copy** of the last surviving `diplom.zip`, with M0.2 edits begun, project skills and A′ materials preserved. This is not a completed diploma, a restored history of Git, or a A′ implementation (green only legacy baseline, see below). The SQL v1 from 13.09 has been irretrievably lost; the nested SQL kit has only been tested on the snapshot 12.09.

<a id="куда-смотреть"></a>

## Where to look.

1. See the [README](../README.en.md) for the current code and the [project skills](../.agents/skills/) for agent workflows.
2. [First handoff](ARCHIVE.en.md#agent-kickoff.md) and [roleplay](ARCHIVE.en.md#agent-skills-roles-2026-09-29.md) are available in the archive.
3. `ADR.md`, `ADR-2026-09-29-GITOPS-SCALE.md`, `ADR-2026-09-29-ATTESTATION-INTEROP.md`, then `AGENT-CONTEXT.md`, `BRIEF-FOR-MAIN-AGENT.md`, `ARCHITECTURE-REPORT.md`. These documents specify **TARGET**, rather than describing the code that has already been implemented. `README.md`, `schema/operation-store-target.postgresql.sql`, `diagrams/09-effect-attempt-state.mmd` and the two protocols are close together – historical references to the 12/22.09 model for resolving links out of context are not new accepted migrations.
4. `witness-signature-check-2026-09-28/` is a saved strict SQL kit, including `run-all-strict.sh`, tests and logs. He's **leakless** into the new base circuit. Do not run a script on a working database: it is designed for an explicitly selected disposable PostgreSQL.
5. [`IMPLEMENTATION-STATUS-2026-09-29.md`](ARCHIVE.en.md#implementation-status-2026-09-29.md) - the exact results of the M0.2 `POTENTIAL-BUGS-AND-GATES.md`: Hypotheses and tests, not proof of error `M0.2-initial-code-2026-09-29.patch` is the historical diff relative to the original ZIP.

<a id="ближайший-обязательный-gate"></a>

## The nearest mandatory gate

On a machine with Go 1.22+, set the dependencies in the usual way and perform from the root:

```sh
go test -buildvcs=false -count=1 ./...
go vet -buildvcs=false ./...
gofmt -l .
for script in minikube.sh scripts/*.sh
do
  bash -n "$script" || exit "$?"
done
bash scripts/test-minikube-context-isolation.sh
bash scripts/test-check-pipeline-context-isolation.sh
bash scripts/test-b08-disposable-stand.sh
bash scripts/test-b08-kind-stand.sh
```

Save exit codes and the red test log before/after correction. Go was not present in the packaging environment. 30.09.2026 on a local copy of Go -check (go 1.26.8) and shell tests ended with the code 0. The `bash -n minikube.sh scripts/*.sh` team then tested only `minikube.sh`, and the rest of the tracks were passed on to him as arguments. The 01.10.2026 syntax of each file is checked separately by the loop above; all checks are completed with the 0 code. Shell tests use fake `kubectl`/`minikube`, a non-living cluster. The M0.2 fixes do not yet prove the exact target authorization prior to effect; the broad legacy paths must remain **demo**. A new Git dot created: `65469e4 first commit` (29.09.2026); history to the archive has not been restored. The `.git` archive was intentionally absent.

<a id="live-пробы-b08-опционально"></a>

## B08 Live Samples (optional)

Samples are optional: they require separately downloaded etcd /kube-apiserver/kubectl binaries (`setup-envtest use -p path 1.37.0 --bin-dir <dir>` from the usage script); ordinary `go test ./...` does not run them (build tag `b08`), without `APRIME_B08_ENDPOINT` tests give SKIP, and SKIP is not evidence.

```sh
B08_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-evidence.XXXXXX)"
export B08_BIN_DIR=/absolute/path/to/envtest/binaries
export B08_STAND_DIR="$B08_EVIDENCE_DIR/stand"
bash scripts/b08-disposable-stand.sh up
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true APRIME_B08_NO_CONTROLLERS=true go test -buildvcs=false -tags b08 -count=1 -v ./conformance/kubernetes
APRIME_B08_ENDPOINT="http://127.0.0.1:${B08_PROXY_PORT:-18001}" APRIME_B08_DISPOSABLE=true go test -tags b08 -count=1 -v ./conformance/b08ext
bash scripts/b08-disposable-stand.sh down --purge
```

Save evidence **outside** of the test environment catalog so that subsequent purge does not destroy it; the complete order of commands is given in `conformance/kubernetes/README.md`.

Bare-test environment boundary: The restrictions listed apply to this naked apiserver without controllers; they do not describe a separate kind run below. Type, webhooks, other versions and B09 require separate checks.

<a id="live-пробы-b08-на-kind-опционально"></a>

## B08 Live Samples on Kind (optional)

**AS-IS:** is a one-time kind-test environment with controllers; you need working Docker and pre-installed kind/kubectl in `B08_BIN_DIR`; script tools do not install, kind can download the fixed digest node image. `B08_STAND_DIR` is the new absolute path; proxy listens to loopback, ambient kubeconfig is not used. This is the test environment test operator’s authority, not the implemented A′ authorization.

**TESTED:** kind v0.33.0 and Kubernetes/kubectl v1.37.0 with digest image fixed; other versions are not covered. A regular `go test ./...` doesn’t run `b08`; all three opt-ins below are needed, and the SKIP doesn’t testify to a pass. Recheck: seven top-level PASS, 200 Create and 200 K13 Update rounds under `-race`, cleanup successful KST-01/KST-02 is closed. HPA verifies minReplicas without metrics-server, GC uses ConfigMap as owner; it is neither metrics-based scaling nor real CRD. These checks do not establish production Guard/PEP, webhook behavior or full B08/B3; B08 and B3 remain open.

```sh
B08_KIND_EVIDENCE_DIR="$(mktemp -d /tmp/aprime-b08-kind-evidence.XXXXXX)"
export B08_BIN_DIR=/absolute/path/to/kind-and-kubectl
export B08_STAND_DIR="$B08_KIND_EVIDENCE_DIR/stand"
export B08_PROXY_PORT=18002
bash scripts/b08-kind-stand.sh up
bash scripts/b08-kind-stand.sh status
APRIME_B08_ENDPOINT=http://127.0.0.1:18002 APRIME_B08_DISPOSABLE=true \
  APRIME_B08_CONTROLLERS=true APRIME_B08_RACE_ROUNDS=200 \
  GOCACHE=/tmp/diplom-go-cache \
  go test -buildvcs=false -race -tags b08 -count=1 -v ./conformance/b08ext
bash scripts/b08-kind-stand.sh down --purge
```

When the test drops, first save manifest and logs outside the state dir, do not copy kubeconfig/keys, then run `down --purge`. If a cleaning error occurs, save the state and tell the host. Details: [recheck](ARCHIVE.en.md#review-implementation-b08-kind-recheck-2026-10-02.md) and [evidence](ARCHIVE.en.md#b08-kind-recheck-evidence-implementation-2026-10-02). **TARGET:** Guard/PEP remains unrealized; this kind-slice does not cover the full B08/B3.

<a id="важно-при-переносе"></a>

## Important when transferring

`.gitignore` stores source codes, `go.mod`, examples of manifestos, migrations, and project skills; it hides local binaries, reports, IDE-state, kubeconfig, and secrets. The archive does not contain local command permission settings and IDE. Before the first commit, check `git status --ignored` and make sure that the new repository does not have keys, kubeconfig, or personal configurations.
