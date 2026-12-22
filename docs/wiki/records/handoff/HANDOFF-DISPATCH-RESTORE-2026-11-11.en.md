# Create protection during OperationStore recovery

<details>
<summary>In other languages</summary>

[Русский](HANDOFF-DISPATCH-RESTORE-2026-11-11.ru.md) · **English** · [简体中文](HANDOFF-DISPATCH-RESTORE-2026-11-11.zh-CN.md)

</details>

<a id="защита-create-при-восстановлении-operationstore"></a>

Audited revision of **ec4d6a6b28a8bba2d7f80dbeb3ea4b9a5199f99f**. The self-review of the implementation and evidence was performed by one developer.

<a id="отправка"></a>

## Sending.

The aprime-dispatch-proxy/v1 profile performs v2 Executor checks, confirms local consumption, and establishes a TLS session with Kubernetes. Before sending it, it captures a single resolution in a separate PostgreSQL with its own storage, TLS and LOGIN. Once COMMIT has been confirmed, the proxy re-verifies the current authority and only then forwards the request. The uncertain COMMIT result prevents this attempt from being sent.

External registration links the authorized request to an exact command. principal/request_id is unique in all eras of the same scope. Changing the token, WorkID, or era does not give a second resolution for the same request. External history survives OperationStore recovery and is available to the operator for verification with independent Witness.

<a id="docker-стенд"></a>

## Docker-test environment

- The first Create received the HTTP 201. Restarting the process and repeating the same request on the source base were rejected by local consume.
- The PostgreSQL logic backup was removed after the marker was fixed and before consuming. After pg_restore, the same marker passed the local consume again. The outside magazine said no. Kubernetes saw exactly one Create before and after recovery, while GET returned HTTP 404 to the site of the remote original object.
- An attempt to issue a second WorkID to the same request was rejected by a unique restriction. A separate authorized request was received by HTTP 201 and the new UID.
- The closure elevated the era to 2 and retained both exterior resolutions. Opening without new LOGIN rejected. After deleting RoleBinding, the previous mTLS account received HTTP 403 on dry-run Create.
- All seven final launch and test environment cleanup checks have passed. The intermediate launch retained proof of replay blocking and ended with a call error in RBAC validation. His report and stderr are included in the package.

On Docker without a network, the 13 source gate checks were passed. hashes 705 inputs are verified with Git audited objects. The Go race ended for 166 packs, with 2427 PASS events and without FAIL. Historical integrity checks were conducted within the source gate. Full initial historical audits have a separate status in the package.

<a id="рабочий-контур-и-границы"></a>

## Working circuit and boundaries

Comparison of the working floor and checkpoint with snapshot prior to work confirmed the 3 sequence, the initial revision of 5 and SHA-256 checkpoint 1dea8a47b337bfaffc64ed8e21f912832680cc632bd53fc0b98d7934aa8c11fe. Inode checkpoint, checksums of saved files and OID work roles matched. Six containers worked, there was no incomplete rotating log. Checking the working circuit was done by reading.

Protection is valid for Creates accepted through an explicitly enabled profile. The working circuit continues the delivery of the trusted state. A proxy deployment requires a separate permission repository and revocation direct Create powers in the protected scope. Transitioning an existing scope requires reconciliation of previously sent operations. The opening of a new era remains an operator procedure with revocation routes fixed and Witness reconciliation. Restoration of the external authority itself, physical primary switching and full reopening procedure require separate qualifications.

[Setting up a protected profile](../../../../sql/dispatchfence/README.en.md) · [Report Docker](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/docker-report.json) · [Audit Kubernetes](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/kubernetes-audit.json) · [Floor and checkpoint reconciliation](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/floor-checkpoint.json) · [Summary and manifesto](../../../../handoff/DISPATCH-RESTORE-2026-11-11-evidence/qualification.json)

[Source document](../../../../handoff/HANDOFF-DISPATCH-RESTORE-2026-11-11.md)
