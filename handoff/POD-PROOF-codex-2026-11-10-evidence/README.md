# Signed Pod proof author evidence — 10.11.2026

Code `4fce2eb72022d6858068efc6aa120929ee51a262`, base `07272e7f`.
[Contract/result and limits](../HANDOFF-codex-signed-pod-proof-2026-11-10.md).
Solo Codex with self-review; general audit deferred. This packet is author
evidence, not independent acceptance or production certification.

| Record | Observed result |
|---|---|
| `live-05` |14 checks PASS; actual001–024 PG/current-head PG, real Executor v2 and separate Witness;2 Create201,40 GET/List responses,5 signed Pod bundles; cleanup/source pins true |
| `mutations-02` |5 copied-source named semantic RED controls, each bracketed by full GREEN;4 tested packages/475 test PASS per green |
| `legacy-live-01` |Old10-check Kubernetes/Deployment Witness scenario passes with024; old v1 outcome refusal remains |
| `legacy-mutations-01` |Old5 named v2 projection/outcome controls retain GREEN → RED → restored GREEN;4 packages/451 test PASS |
| `current-gate-02` |Build/vet/gofmt/race, evidence suites and5 driver vets pass;47 packages/2415 test PASS/zero FAIL, old Groovy SKIP; gate exit1 only missing historical45512a8 tree |
| `openssl-verification-02.json` |7 Pod envelopes and3 trust bundles verified with standalone PAE/OpenSSL3.5.7, without project Go |
| `source-bindings.json` |622 current-source hashes checked against the code commit;3 cached tool inputs separately identified;17 changed paths |
| `cleanup-observation.json` |No owned aprime containers/networks or remaining private runtime directories; private root0700 |

`live-01`/`live-02` are retained failures from the TypeMeta mismatch. The latter
records5 charged200 reads before refusal. `live-03` preserves the test helper's
multiline definition error; `live-04` preserves the correctly detected CAS fault
that escaped a wrong-module exception handler. `live-05` is the complete success
after those fixes. Snapshots bind preceding implementations. `mutations-01`,
`unit-01` and `current-gate-01` are earlier successful source checks, not relabeled
final-current inventories. `unit-01/command.json` retains its original09.11
output path; the unsealed new packet moved to10.11 when local date advanced.
`openssl-verification-01.json` retains the initial outer base64-LF decoding
failure; no signature was declared invalid or accepted by that failed run.

Public object/envelope bytes concern synthetic owned-lab objects. Runtime
client/signing/admin/CA keys were private temporary files outside the runtime
role mounts and removed. CLI outputs expose receipt/factual metadata only.
No user cluster, remote deployment, real KMS key, Alpine image or new download
was used. Qualification/current enrollment publication remains an operator
fixture, with the existing90s/30s bounds retained.

```sh
python3 -I -B handoff/POD-PROOF-codex-2026-11-10-evidence/verify.py \
  --repo /home/user/Documents/diplom-magistr-main
python3 -I -B handoff/POD-PROOF-codex-2026-11-10-evidence/verify-envelopes.py \
  --output /tmp/pod-crypto-recheck.json
```

`verify.py` checks the manifest/file set, explicit absence of Go FAIL in all green
logs, named RED causes, completion inventories, mandatory cleanup/source flags,
exact signed byte/context relationships, actual API actors/URIs, nonterminal
results, historical blocker and optional current source hashes. It checks saved
execution consistency; it does not replay live authority. The separate crypto
command actually re-verifies signatures. `check-verifier.py` injects FAIL,
cleanup=false and source-hash faults into public packet copies, recomputes the
manifest, requires refusal, then restored GREEN. A manifest can be recomputed;
it is not an authenticated provenance mechanism.

Signed present-Pod inspection is implemented/tested for the reference tuple.
Atomic cross-resource snapshots, causality, terminal v2 outcome/KMS, production
qualification/root custody/restore and independent acceptance remain OPEN.
