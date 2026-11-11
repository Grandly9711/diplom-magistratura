# Qualified Pod terminal metadata: author evidence

Code `bbab1875706149f3dc93494cf8d499d80cd4f441`, base `b2371008`.
[Scope, trust limits and next work](../HANDOFF-codex-pod-finalization-2026-11-10.md).
Solo implementation/self-review; general audit deferred. This packet checks
specific author observations, not independent acceptance or complete coverage.

```sh
python3 -I -B handoff/POD-FINALIZATION-codex-2026-11-10-evidence/verify.py \
  --repo /home/user/Documents/diplom-magistr-main
python3 -I -B handoff/POD-FINALIZATION-codex-2026-11-10-evidence/verify-envelopes.py \
  --output /tmp/pod-finalization-public-crypto.json
```

`verify.py` checks manifest inventory, explicit Go FAIL absence in GREEN logs,
named expected RED failures/restorations, required cleanup/source conditions,
recorded actual reads/receipts/state accounting and optional current sources.
It does not rerun live services, authenticate this unkeyed manifest, supply a
current authority or turn SQL metadata into trust. OpenSSL rebuilds DSSE PAE
without project Go code and uses only saved public test bytes/keys.

| Record | Observed result |
| --- | --- |
| `current-gate-01` | Current build/vet/gofmt/race/evidence checks pass;47 tested packages/2486 test PASS/zero FAIL, existing Groovy SKIP. Whole gate exit1 solely absent historical45512a8. |
| `unit-01`, `unit-02` | Four packages,544 then546 test PASS. Second run includes fixed physical cluster/domain counterexamples. |
| `context-red-01` | Intentional pre-fix RED: physical-cluster and control-domain subtests authorize unsafe inputs. Preserved as FAIL, never counted as GREEN. |
| `live-01` | Failed receipt recovery after persisted COMMIT: ambiguous plan_id join. Cleanup/source pins true; two positive Pod envelopes retained. |
| `live-02` |17 checks, five real Creates/48 independent Witness reads/six positive bundles. Two legitimate terminal completions, races, rollback, lost COMMIT, scope/OID/RC/ACL, head/key revocation and wrong-key refusal. |
| `mutations-01`, `mutations-02` | Initial four controls over544 tests; final five controls over546. Full GREEN → named semantic RED → restored full GREEN for every control. |
| `selection-regression-mutations-01`, `pod-regression-mutations-01` | Previous four selector and five Pod semantic controls pass over546 tests. |
| `selection-regression-live-01` | Previous14 checks pass: two Creates/40 reads/five bundles, seven nonterminal selections across two DBs6+1. |
| `openssl-verification.json` |13 positive Pod envelopes, three trust bundles verify; one wrong-key envelope refuses against the actual Witness key from verified trust. |
| `source-bindings.json` |646 files bound to code commit,14 changed paths, three separate cached tool input hashes. |
| `cleanup-observation.json` | No remaining owned aprime containers/networks or private runtime directories; private parent mode0700. |
| `checker-controls-02.json` | Rehashed explicit Go FAIL, cleanup=false and current-source hash faults refused, each followed by restored GREEN. |

`live-02` explicitly records a **false DB-only succeeded assertion** made with
the allowed finalizer SQL credential and wrong-key bytes. `dbAssertions` labels
it `trustedOutcome:false`; actual runtime and OpenSSL reject those bytes. It
creates neither binding nor attestation; old v1 outcome refuses v2. The two
legitimate receipts and this untrusted assertion are counted separately.
No v2 external outcome/KMS permission follows from any DB terminal metadata.

Qualified completion means observed intended state, with unknown causal history.
It creates no ResourceBinding, owned Update, retry, refund or hold release.
Primary/head authorities have no distributed atomic transaction. Future v2
outcome/freeze/sign consumers must independently repeat exact proof/retained
context/current authority verification. Production custody/restore/qualification
and the missing historical revision remain open.

`before-fix-source-bindings.json` pins four production snapshots to `live-01`
and a fifth snapshot of the added context counterexample tests. Failed runs and
their original logs remain unchanged. Captured public fixtures are disposable
lab assertions, not production roots or externally accepted qualifications.

`checker-controls-01.json` remains false: all injected faults refused, but the
control helper expected the later current-file diagnostic for a source hash
fault. The verifier actually refused it earlier at current-gate/source binding.
The helper snapshot is retained. Only the expected diagnostic was corrected;
`checker-controls-02.json` records the complete restored sequence.
