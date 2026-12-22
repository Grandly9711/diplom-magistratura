# Two Retain controller replicas

<details>
<summary>In other languages</summary>

[Русский](README.md) · **English** · [简体中文](README.zh-CN.md)

</details>

[Overview](../../../README.en.md) · [Module directory](../../../docs/wiki/modules.en.md)

Two deployments use separate certificates for the same enrolled object and plan. The controller closes admission and removes its own finalizer.

Before rollout match the pinned image digest and actual UID, generation, namespace and plan ID to both profiles. Each replica has its own client certificate. When deleting the enrolled object, correlate database records and Kubernetes audit events by UID and time. Acceptance requires one plan closure and preservation of the foreign finalizer. Measure the application separately using an HTTP check.

**How to interpret the result**

For acceptance match a single closure record with both replicas’ audit events and check the other finalizer survives. Measure application availability separately.

**Objects and fields**

| Element | How to read it |
|---|---|
| Object and plan | Name and namespace locate the resource. Its actual UID and plan ID bind closure to the correct release. |
| Finalizer and closure record | Check the plan closure record and remaining Kubernetes finalizers independently. Availability needs application observations. |

Implementation · [kustomization.yaml](kustomization.yaml)

Check or fixture · [check-profiles.py · require](check-profiles.py#L19)

[Definitions](../../../docs/wiki/entities.en.md#gitops) · [Algorithm](../../../docs/wiki/workflows.en.md#retain) · [Cryptography and image admission](../../../docs/wiki/cryptography.en.md)

**Reproducing from the repository root**

This runs a local check. Inspect which cases executed and any skips before citing the result.

```sh
python3 -I -B conformance/retainpackage/test-profile-pair.py
```

<a id="record"></a>

<a id="два-экземпляра-secureworkload-retain"></a>

## Two copies of SecureWorkload Retain

The package runs two instances of `aprime-secureworkload-retain watch` for a registered `test-ns/release` and one plan. Each Deployment requests one Pod, has its own selector and mounts its replica certificate. Separate certificates allow you to link Kubernetes audit requests to a specific instance. The Linux/amd64 and digest OCI manifesto are enshrined in the package. [Resource composition](kustomization.yaml) · [Source and measurement of Retain](../../../handoff/retain-2026-11-27/README.en.md)

<a id="проверка-до-развёртывания"></a>

### Pre-deployment verification

From the root of the project, execute one command. You will need Docker and Python 3.11 or later. The new `tmp/` catalogue will be printed at launch.

```sh
python3 -I -B conformance/retainpackage/run-docker.py
```

The assembly container receives modules Go, umoci 0.5.1 and kubectl 1.37.3. If the official kubectl is already saved inside the project, ask for `APRIME_GITOPS_KUBECTL_FILE` or `--kubectl-file`. The `--envtest-archive` option accepts the archive with `controller-tools/envtest/kubectl`. If it has a 1.37.0 client from the November kit, the container will download the fixed 1.37.3 release. Before assembly, the container is disconnected from the network. The team collects the executable file from the Git kit, checks the contents of the OCI layer and the Kustomize result, checks the profiles and runs the image through Docker. The host stores text logs, JSON and YAML. In `cleanup.json`, the result of deleting temporary resources is recorded.

| Observer | What's checked locally |
|---|---|
| Build Go 1.26.11 and umoci | From the working tree and from a clean copy of the source obtained the same executable file with SHA-256 `f9c755ff09ae7f1187c8fbc5ebc070fa02843270bf06d239e2b0a1d6fac830a4`. Digest OCI Manifesto - `sha256:e382ae1cd8cd28c922c825e8d25323cce0379dffdaa8738b4a7f10f4cb7a5294`. |
| Kustomize 5.8.1 and YAML verification | The basic set includes eight resources, including NetworkPolicy for both replicas. An overlay with two outgoing politicians contains ten resources. For `a` and `b`, different Secrets and selectors are selected, a common Secret database and one digest image. The admission policy and its binding have a cluster area. The modified tag, the substitution of the Secret second copy, the intersection of selectors and the additional right to write are rejected by each in their control. |
| Local HTTPS receiver | An executable file from the verified layer downloaded both completed templates with certificate time paths. The receiver saw two different certificates and received GET from each instance in the `test-ns/release` area. The receiver returned the envisioned test environment HTTP 403. The profile with the fingerprint of another instance ended with the 1 code when the identity was loaded. |
| Docker | The entry point from the `65532:65532` user returned the 2 code in the absence of arguments. In the absence of a profile file and with an unfilled template, the 1 code is obtained with a separate cause in the stderr. |

`image.json` contains three different SHA-256 s for manifest, Docker configuration and executable. For the `image` field Kubernetes, the value of `manifest` is used. The `replicas.json` file shows post-assembly mounts of YAML, `profiles.json`-fingerprint temporary certificates and actual requests. The entry point controls are stored in `entrypoint.json`. The current receiver observes HTTPS to API. The results of PostgreSQL plan processing are collected in four previous experiments. To assess the availability of an application on the nodes of the target data cluster, this experience is not enough.

<a id="входы-целевого-стенда"></a>

### Target test environment inputs

For each replica, the CPU request is `100m` and the memory `64Mi`. The limits are `500m` and `128Mi`. These are the initial values for test environment. Their sufficiency under load has to be measured.

Basic NetworkPolicy isolates incoming and outgoing traffic from both Pod s with the `app.kubernetes.io/name=aprime-retain` tag in `test-ns`. To work each replica needs two outgoing TCP connections - with Kubernetes API and PostgreSQL. Add one policy to the target Kustomize overlay from filled profiles A and B. In the new directory, the next command forms YAML for validation before publication. The `APRIME_RETAIN_PROFILE_A` and `APRIME_RETAIN_PROFILE_B` variables contain paths to the profiles of the corresponding replicas.

```sh
mkdir tmp/retain-overlay
python3 -I -B k8s/argocd/retain-pair/render-egress.py a "$APRIME_RETAIN_PROFILE_A" > tmp/retain-overlay/egress-a.json
python3 -I -B k8s/argocd/retain-pair/render-egress.py b "$APRIME_RETAIN_PROFILE_B" > tmp/retain-overlay/egress-b.json
cat > tmp/retain-overlay/kustomization.yaml <<'YAML'
resources:
- ../../k8s/argocd/retain-pair
- egress-a.json
- egress-b.json
YAML
kubectl kustomize tmp/retain-overlay
```

The generator reads from the profile version, purpose and addresses. The policy selects a specific replica and allows each numerical IP only with its TCP port. For IPv4, the prefix `/32` is used, for IPv6 - `/128`. Changing the address requires updating the relevant policy. On the target test environment, check for NetworkPolicy support in CNI, the effect of Service address translation, and other policies allowing traffic by the same Pod. Kubernetes combines the permissions of all relevant policies. [Semantics NetworkPolicy](https://kubernetes.io/docs/concepts/services-networking/network-policies/)

The administrator specifies the name of his registry instead of `registry.invalid/aprime/retain` and places there an image with the specified digest. The recipe for creating a OCI layout in a prepared container takes the source root snapshot and a new destination directory. [Assembly recipe](../../../conformance/retainpackage/build-oci.sh)

The operator receives the identifiers of the registered storage, plan, physical cluster, UID and the initial positive generation of the received object. OperationStore requires a chain of migrations through 040, as well as a pre-registered LOGIN Retain for this plan with the role of `pipeline_secureworkload_finalizer`. The cluster needs the corresponding CRD and namespace `test-ns`. The template is designed for `aprime.example.test` group, `release` resource and `aprime-lifecycle-owner` admission policy. [Profile pattern](profile.template.json) · [Ownership policy of finalizer](../lifecycle-finalizer/policy.yaml)

The digest in the base manifest identifies the historical package. For deployment with migration 040, build Retain from the current commit and put the resulting digest in the deployment overlay.

| Secret in `test-ns` | Contents and area |
|---|---|
| `aprime-retain-api-a`, `aprime-retain-api-b` | Each has its own filled `profile.json`, `ca.crt`, `tls.crt` and `tls.key`. Two Kubernetes client certificates are issued to different keys with a `aprime-lifecycle` username. Role binding restricts access to SecureWorkload. |
| `aprime-retain-db` | Common to the two replicas `ca.crt`, `tls.crt` and `tls.key` of the registered LOGIN database. DB and Kubernetes certificates are different identities. |

For each copy, fill out a copy of the template. Replace the `Generation: 0` with the original generation from the registration. Both instances have the same Registration and database parameters. For API and database, specify the numerical address with the port, the TLS name and the pre-known SHA-256 SPKI server. `CADigest` is calculated from the exact bytes of the PEM file, `CredentialDigest` from the DER client certificate, `LeafSPKIDigest` from the DER structure of the SubjectPublicKeyInfo server certificate. Each Secret is mounted by read-only. Delivery of certificates and registration are carried out by the holders of the relevant authority. [Nominal role and reference](access.yaml)

<a id="сверка-профилей-с-регистрацией"></a>

#### Reconciling profiles with registration

Before you create Secret, you can find a confused plan, a profile of another replica, or reuse of one key in two API certificates. The team needs Python 3.11+ and OpenSSL. Prepare the following public entrances within the project.

| Variable | Contents |
|---|---|
| `ENROLLMENT` | A file from the registration owner with a `registration` object as in `retain-enrollment.json` local test environment. Take it regardless of both profiles. |
| `PUBLIC_API_A`, `PUBLIC_API_B` | Two catalogs. Each contains a filled `profile.json` corresponding to `ca.crt` and `tls.crt`. |
| `PUBLIC_DB` | Catalogue with common `ca.crt` and `tls.crt` for PostgreSQL. |

```sh
python3 -I -B k8s/argocd/retain-pair/check-profiles.py "$ENROLLMENT" "$PUBLIC_API_A" "$PUBLIC_API_B" "$PUBLIC_DB"
```

The team reads only the files listed. With the code 0, it outputs the aligned plan, UID, generation and UTC validation point. The replicas must match the registration and connection to the database, and the public keys of the two Kubernetes certificates must differ. fingerprint CA and customer certificates are checked and their compliance with the package paths. For three customer certificates, the time of verification must lie in the `[NotBefore, NotAfter)` interval. The `--at` option takes time with a time zone. When a discrepancy occurs, the command returns 2 and indicates the field or identity in the stderr.

The check is done offline. At launch, Retain separately verifies private key’s compliance with the certificate. The server key, mTLS, LOGIN rights and application availability are observed on the running test environment.

To measure availability, pre-select one application GET with known status and response body. Save the client log, DELETE audit, and the time of the first receipt return. From this data, you can count the share of successful requests before deletion, in the recovery window and after it. The log format is checked separately on the local HTTP control. [Commands, data and output boundaries](../../../conformance/releaseadmission/README.en.md#запросы-приложения-во-время-восстановления)
