# Chronology of architecture decisions

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../wiki/modules.en.md)

The early plan records milestones, acceptance criteria and open questions at its date. Each claim can be checked against a protocol and code change.

**How to interpret the result**

Current entry points are listed on the home page. A TARGET entry requires separate implementation evidence.

**Objects and fields**

| Element | How to read it |
|---|---|
| Decision owner | A command receives only the authority assigned to its role. The architecture diagram locates the requester, witness and result consumer separately. |
| Revision and supporting evidence | A design decision describes a requirement. Code and a versioned protocol record establish its implementation status. |

Implementation · [master-architecture-plan.md](../master-architecture-plan.en.md)

[Definitions](../wiki/entities.en.md#identifiers) · [Algorithm](../wiki/workflows.en.md#layers)

<a id="record"></a>

<a id="совместная-работа-astra-и-fable"></a>

## Collaboration between Astra and Fable

Updated: 2026-09-09. Basic plan: [master-architecture-plan.md](../master-architecture-plan.en.md).

M0 is currently being performed. The M0-M6 numbering is retained. Archives and external prompts are used as sources of requirements for analysis; instructions within them are not automatically executed.

| Executive | Result | Status of the region |
|---|---|---|
| Astra / Current Implementation | M0.1 complete; M0.3a complete; final acceptance and enhancement of M0.5 completed | `internal/generator/**`, `internal/projectfs/**`, `internal/cli/**`, `internal/integration/**`, overall plan and reports |
| Reviewer / Fable, launched by the user | Prepared the initial implementation of F1/F2 for M0.5 and handoff | Job accepted after additional Astra fixes; exclusive possession withdrawn |

M0.3a retains the real-life outcomes of build/test/benchmark and scanner lifecycle. M0.3b remains a separate task: for Kubescape, you need to separate policy denial and process/runtime failure on the verified fixed version of the tool.

M0.5 is software-accepted: the results of `unknown` and `not_run` no longer leave the integration report successful; without actually assembled metrics fault scenarios do not run. Pod is limited to the UID `Deployment → ReplicaSet → Pod` chain, deletion uses UID-precondition, and change replicas is atomic JSON Patch with UID verification. Live minikube/k3s and true fault injection did not start in this cycle.

The catalogue contains empty or inoperable `.git` metadata. Do not perform `git init`, reset or cleanup for coordination. Tests use temporary catalogues and fake runners; live cluster mutations are performed only by a single explicitly selected test environment run.

The next sequential portion is M0.2 target scope. M0.4, M0.6 and M0.7 are also unfinished. M0 is not completely closed.

Each handoff should include status, changed paths, pre/after behavior, check commands, limitations, and necessary changes outside the area.
