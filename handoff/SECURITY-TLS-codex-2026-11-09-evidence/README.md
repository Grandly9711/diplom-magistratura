# Feed certificate session expiry — 9 November 2026

Fix `b3f6af37`, solo implementation/self-review. The supplied review probe is
preserved unchanged with its hash and source. Its counterexample was adapted to
real loopback TLS/HTTP and explicit event-controlled trusted clocks. No long sleep,
generic EOF, bind/compile/setup failure counts as a semantic authorization denial.

Both `baseline` and `baseline-02` return five named HTTP200-vs403 failures: kept
alive expired leaf/CA, blocked read crossing leaf/CA expiry, and the old channel
after same-SPKI renewal. Baseline02 moves Fatal assertions into the test goroutine;
it retains the same actual HTTP assertions and failures.

`green` passes the focused delivery/CA/SPKI/route suite and verified-path matrix.
The final full Go run additionally tests rejection of dynamic TLS configs that
could select a different handshake clock. `go-01`: build/vet/race/gofmt exit0,
44 tested packages,2137 PASS test events, zero FAIL, one unchanged Groovy testSKIP.
Architecture checks are included in the full suite. The Go image is pinned Debian
Go1.27.3 `sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c`.

`controls-01` uses isolated copies only and requires full **GREEN → named RED →
restored GREEN** for each of three rules. Removing pre-read time authorization
calls Reader after expiry; removing post-read authorization returns a snapshot
after blocked-read expiry; checking only leaf time misses expired CA. Compilation,
TLS setup, timeout or wrong-test failures cannot count. All restorations and source
pins pass, and temporary source copies are removed. The old mutation runner and
historical evidence remain untouched.

The adapter captures the same trusted static TLS Time function for handshake and
both per-request checks; nil chooses system time. It checks the actual TLS
VerifiedChains, requiring one complete current path, with inclusive X.509 endpoints.
Missing authentication/path fails closed. Expiry before read prevents Reader.Read;
expiry afterward discards its result.403 plus Connection:close precedes checking
EOF. The fresh expired leaf is refused specifically as expired, while a new valid
same-SPKI certificate works on a new channel and does not renew the old one.

This is transport-reader expiry authorization, not a new revocation source or
change to trust-state signatures, consumer floors, TTLs or KMS. Signed bytes,
existing CA/clientAuth/SPKI/Host/route behavior, historical migrations/goldens and
formal invariants are preserved. The full missing-revision historical gate was
not rerun or reclassified.

```sh
python3 -I -B conformance/truststatedelivery/expiry_mutate.py --output /tmp/new-expiry-controls
```

The runner requires the preprovisioned pinned image/public module/build cache
under ignored workspace paths. Manifests check consistency, not independent
acceptance. The fixture PKI private keys are ephemeral, not included in evidence.
