Owner decision 26.10.2026, AD-03/AD-04 implementation qualification.

latest-run.json is the FULL owner-run3: 4 expected RED, 57 GREEN, 8 semantic
mutant kills, 3 installation checks, 21 preserved outcome regressions from 010.
cleanup=true; sources_unchanged=true. Source hashes were compared to actual
current bytes at packaging. current-gate.checks.json: 11/11, Go 1.27.3.
actionlint.json: pinned actionlint 1.7.12, exit 0, final workflow SHA-256.
GitHub-hosted CI was not observed. Five nested Go/PG live baselines were not
repeated; revision-pinned historical protocol checks do not reproduce lost
historical local-preservation claims.

raw-runs.tar.gz contains owner-red1 (missing coordinator API on ce202a7),
owner-red-fresh (expected full-case failure exposing session reuse), owner-run1
(before single-Attempt session enforcement), owner-run2 (fresh session required,
old baseline loader), owner-run3 (final, archive-based pinned predecessor),
owner-gate4 and owner-go-red (new Replay test with predecessor Go FSM, expected
exit 1). Read raw command/snapshot records for each precise source revision.
All archive members were read back and verified against raw-files.json.
Prior packets, their manifests, run10 and the lost pre-restart runs are untouched.

The no-dispatch mutant test deliberately removes redundant core CHECKs and
injects an operator-only malformed Proposed projection with a durable marker.
It isolates the API barrier; this is NOT a present runtime exploit. Without
that predicate the API really returns success. Deny/NoOp mutants similarly
reach wrong successful cancellation; setup errors never count as kills. Session
reuse mutation removes both API and UNIQUE enforcement as one semantic defect.

The global historical fence is not a scoped lease. An unjoined aprime_gate
namespace is refused. The tested profile has no production PEP/TLS/kind path,
Ed25519/DSSE implementation, HA or restore qualification. Go Replay validates
structural records, not cancellation actor/clock/proof authenticity. Those
checks belong to SQL/API and eventually the signed runtime boundary.
AD-03/AD-04 author implementation is ready for independent review; TI-01 is OPEN.
