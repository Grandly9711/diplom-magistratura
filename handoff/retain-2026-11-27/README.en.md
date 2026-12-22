# Retain build provenance

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../README.en.md) · [Module directory](../../docs/wiki/modules.en.md)

The inventory links a Git snapshot, module versions, migration files and measured Retain package. Its verification report identifies a specific digest.

**How to interpret the result**

A new build has its own identifiers. For rollout compare the registered imageID and the two replica profiles.

**Objects and fields**

| Element | How to read it |
|---|---|
| Object and plan | Name and namespace locate the resource. Its actual UID and plan ID bind closure to the correct release. |
| Finalizer and closure record | Check the plan closure record and remaining Kubernetes finalizers independently. Availability needs application observations. |

Implementation · [provenance.json](provenance.json)

Check or fixture · [package-check.json](package-check.json)

[Definitions](../../docs/wiki/entities.en.md#gitops) · [Algorithm](../../docs/wiki/workflows.en.md#retain) · [Cryptography and image admission](../../docs/wiki/cryptography.en.md)

<a id="record"></a>

<a id="проверенная-версия-secureworkload-retain-v2"></a>

## Verified version of SecureWorkload Retain v2

Git-committee `0439934f93fa271a8ea5f04eefbc679d52280574` saves 69 project files included in the Retain build for Linux/amd64, and 39 migrations OperationStore. For each file, SHA-256 is checked against the source list of the previous reception. Versions of the three Go modules are set by their `go.mod` and `go.sum` files. The original HEAD of the project is `947e2c3b`. A measured work tree with local changes has a separate identifier. [Git Identifiers and Archive Checksums](provenance.json)

You can get the source from this set from the root of the project.

```sh
mkdir -p "$PWD/tmp"
out=$(mktemp -d "$PWD/tmp/retain-source.XXXXXXXX")
git bundle verify handoff/retain-2026-11-27/source.bundle
git clone -q -b retain-linux-amd64 handoff/retain-2026-11-27/source.bundle "$out/source"
git -C "$out/source" rev-parse HEAD
```

In four local runs, each plan was closed once. In Kubernetes's response, the finalizer of the other component was retained for the previous UID. The observer received the first full string of `released` via 220, 773 through 223, and 329 ms from starting the returning process. The archive contains source logs, table, count scripts and verified diff test environment. [Measurement materials](timing.zip)

Python 3.11 or newer is sufficient for independent counting. Teams use the above catalogue.

```sh
python3 -I -B -m zipfile -e handoff/retain-2026-11-27/timing.zip "$out/timing"
(cd "$out/timing" && python3 -I -B conformance/releaseadmission/test-retain-times.py -v)
```

The finished package of two copies contains a profile template, a nominal role and manifestos with a fixed image. The build protocol specifies the image digest, the receiver mTLS observations, the Docker completion codes, and the source verification results. [Package and playback command](../../k8s/argocd/retain-pair/README.en.md) · [Protocol of preparation for cluster experience](package-check.json)
