# Signed platform assertion verifier — author evidence

Code `0ecb43cf8ebdc2197578e2d0862402f2d336658c`, base `5867d5a5`.
Solo Codex/self-review/local commits; general audit deferred.
[Scope and remaining integration](../HANDOFF-codex-platform-qualification-2026-11-09.md).

| Accepted evidence | Outcome |
|---|---|
| `current-gate-02` | build/vet/race/gofmt, evidence tests and five nested vets pass;45 tested packages/2292 test PASS/zero FAIL/one old Groovy SKIP; sources unchanged |
| `mutations-02` | Three isolated-copy named REDs, each between full GREEN/restored GREEN183 test PASS; cleanup/source pins true |
| `live-02` |39 actually signed assertions,40 compiled CLI processes:1 exact positive/39 expected exit1 and empty stdout, including actual SA recreation; cleanup/source pins true |

The full current gate still exits1: historical protocol verification cannot read
missing Git tree `45512a800a3db5471acf5e532b513176fa11b4a1`. Overall `accepted=false`
is preserved. No production v2 dispatch or dynamic current publisher/floor is
enabled. The verifier checks a separate signed assertion, exact independent
reference/enrollment, root purpose/separation and short-lived time window.
The entire trusted config/clock restore is outside this slice. Future runtime
integration must authenticate/fence current pins and recheck under its primary
clock; an operator CLI result is not a serialized Guard or send capability.

The live stand is the existing owned kind0.33.0/Kubernetes1.37.0/Cilium1.20.4
profile, with pinned Debian Go1.27.3 and the immutable local scratch probe image.
No Alpine or user cluster. A candidate Running Pod,16 direct API Forbidden cases
and one binding removal/restoration control are recorded separately from CLI
qualification verification. The issuer is an in-memory test-only Ed25519 root,
not a production signer or proof of a physical trust boundary. Public facts bind
actual namespace/SA UIDs, CA-authenticated API certificate/SPKI and declared
policy/config projections. Their precise projection rules are in the conformance
README. This is bounded author evidence, not a general platform/security audit.

The CLI gets only read-only public inputs and binaries with network-none. Every
semantic negative's signature passes a separate real Go DSSE verification before
its CLI check. For31 foreign Spec cases, the exact bad signed payload digest is
pinned while the independent expected Spec stays correct: bad crypto/hash cannot
substitute for `ErrClaims`. Other cases exercise revocation, time, epoch/revision,
root reuse and a real recreated SA. The positive must return the entire expected
reference/schema and exact signed validity window. Binary SHA256s are recorded.

## Reproduction

Use fresh output directories and the prepared public cached images/tools/modules:
[`conformance/platformqualification/README.md`](../../conformance/platformqualification/README.md).
It documents the real CLI, mutation and owned live commands. Required current
gate: `python3 -I -B scripts/check-aprime.py --output <new-directory>`; this run
used pinned Docker Go with public cache mounts at the gate's fixed paths.
Do not change inventoried files (including README/schema/tests) during a run.

## Preserved preliminary/failed attempts

- `enrollment-red` deliberately omits enrollment comparison. It exposes31 signed
  foreign Specs and missing Spec. It also catches a separate positive-fixture
  error: a new revision's independently retained revision pin was not advanced.
  The old source/test snapshots and exact log remain; this whole run is not a
  clean acceptance/mutation claim. Final controls are in `mutations-02`.
- `protocol-green-01` is the intermediate71-PASS protocol run after fixing the
  reference fixture and adding enrollment comparison. Later final tests expand it.
- `current-gate-01` additionally fails `TestPackageBoundaries`: new crypto adapter
  imports had not yet been registered. The old guard snapshot is retained. The
  final guard grants only that exact adapter→DSSE/strictjson pair; new negative
  boundary cases retain DB/session/policy/subpackage/application restrictions.
- `mutations-01` and `live-01` are successful intermediate source revisions.
  Final02 runs include the explicit bridge, binary digests and stronger positive
  output matching. No previous report/hash/status was rewritten.

## Consistency and source bindings

`MANIFEST.sha256` covers the exact packet file set. `source-bindings.json` binds
the final code/input files to the code commit; optional `--repo` compares a current
checkout. The checker reads raw Go JSON for FAIL events/completion counts and
requires named semantic RED/restored GREEN. It checks native CLI cases/results,
mandatory cleanup/source pins, actual UID change, explicit v2-closed status and
the known historical blocker. It does not trust a printed PASS alone.
`check-verifier.py` records three GREEN→RED→restored GREEN controls in
`verifier-controls.json`: inject an explicit Go FAIL, clear required live cleanup
and substitute a source hash. Each fault has a freshly rebuilt manifest, so
integrity hashes alone cannot satisfy the semantic checks.

```sh
python3 -I -B handoff/PLATFORM-QUALIFICATION-codex-2026-11-09-evidence/verify.py \
  --repo /home/user/Documents/diplom-magistr-main
```

Unkeyed hashes and this author consistency checker are not independent execution,
an external timestamp, instant revocation or complete architecture acceptance.
No SQL/formal/dependency, original v1 codec, old signed format/golden or historical
evidence was changed. Existing Executor bootstrap/policy/transport stay v1-only.
