# Present-Pod v2 KMS author evidence — 10.11.2026

Code `11e62d2a432c6ee7c8d04b21a0e243b4100b6dcc`; initial implementation `6a938272`, base `b3e14465`.
One Codex, self-review/local commits. General audit deferred. This is an author
consistency packet, not independent architecture or production acceptance.

- Final `live-07`:28 checks,17 actual Executor Creates,136 independent Pod
  Witness reads, real PostgreSQL/OpenBao UBI nonexportable P256 signing.
- Initial `live-03`/04 pass26/27 checks before Controller enrollment hardening;
  they do not prove the final narrower membership. Their exact sources remain.
- Four failed live setup/control attempts (01,02,05,06) and one failed snapshot-
  packaging/host gate (02) stay failed. No original stdout/report is rewritten.
- Root Go race:48 tested packages/2576 PASS, zero FAIL, one original Groovy SKIP.
  Current build/vet/gofmt and source/evidence checks pass. Whole gate remains
  exit1 only for missing historical45512a8 in final01/03/04 source gates.
- Five new Go controls plus eight previous freeze controls require full
  GREEN → named semantic RED → full restored GREEN. Three final SQL controls
  cover signer inheritance, exact frozen payload and historical scope.
- Previous22-check freeze live regression:6 Creates/48 Witness reads. It is
  pinned to the initial signing source, before the role-only hardening.
- Separate manual PAE/OpenSSL verifies41 saved outcome envelope records,
  including replay and partial-run duplicates, and two false SQL signatures.
- 678 code files, three prepared tools/inputs,12 implementation paths are bound
  to Git. Source snapshots use `.snapshot`, never Go package files.
- Cleanup/source stability are mandatory. Only public keys/signatures and
  sanitized lab transcripts are retained; no runtime private keys or tokens.

`verify.py` checks hashes, explicit Go FAIL events, expected semantic REDs,
mandatory cleanup/source pins, current versus historical gate status, actual
Create/read/UID audit correlation, frozen/PAE/result bytes, provider profile,
charges/acceptance/historical labels, retained failures and precise source
versions. Its unkeyed manifest is not authenticated provenance. Run:

```sh
python3 -I -B handoff/POD-OUTCOME-KMS-codex-2026-11-10-evidence/verify.py --repo .
python3 -I -B handoff/POD-OUTCOME-KMS-codex-2026-11-10-evidence/verify-envelopes.py --output /tmp/pod-kms-public-crypto.json
```

`check-verifier.py` injects rehashed explicit Go FAIL, failed cleanup and changed
command-source pin into a public copy, requires rejection, then restored GREEN.
This checks three known false-PASS defects, not completeness against tampering.

The v2 signed statement still means `succeeded / fields_match / unknown /
unbound`. SQL accepted rows/history alone carry no actual signature or CI
permission. Offline/current independent v2 consumer, distributed primary/head
restore fencing, production key/root custody, policy distribution and binding/
owned Update remain open. See the adjacent KMS handoff for commands and limits.
