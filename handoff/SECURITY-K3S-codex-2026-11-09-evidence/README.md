# P1 private k3s admin and separate CI observer

Source commit `a584f72c3c267f4d7546b8dc6288bcab74d2b604`, baseline `0461048f`.
Author/self-review: one Codex. No general/independent architecture acceptance.
See [handoff](../HANDOFF-codex-security-2026-11-09.md) for precise boundaries.

Root/shell/typed systemd fixtures (synthetic /etc only inside this container):

```sh
docker run --rm --pull=never --network none --read-only \
  --tmpfs /stand:rw,exec,mode=0755 --tmpfs /tmp:mode=1777 \
  --tmpfs /etc/rancher/k3s:mode=0755 --env APRIME_DISPOSABLE_ROOT=/stand \
  --mount type=bind,src=/absolute/project,dst=/src,readonly \
  sha256:db8b033ac9840d095f91ef0f41e72bd03ed86f80fb32a90214a1c5997a9e423c \
  python3 -I -B /src/scripts/test-k3s-admin.py -v
```

For the original shell RED use the same command with
`--setup-source /src/handoff/SECURITY-K3S-codex-2026-11-09-evidence/setup.before.snapshot`.
The original shell snapshot is Git-pinned to the baseline; the checker/fixtures
remain current. Six shell assertions fail semantically. `admin-mutations.json`
records baseline GREEN → remove private-mode check RED → restore GREEN → remove
persistent-prefix check RED → restore GREEN, using only a temporary source copy.
The full restored suite has 13 methods. `process-title-red.*` is a self-review WIP
positive counterexample, not an upstream legacy finding.

File writer: use the cached Debian image, read-only /src and /tmp tmpfs to run
`python3 -I -B /src/scripts/test-ci-observer-config.py -v` (5 methods).
The real owned API command and prepared image/tool requirements are documented
in [ciscope](../../conformance/ciscope/README.md). `ci-live/report.json` contains
actual HTTP status/Status records, two semantic RBAC controls, source digests,
versions and successful cluster/network cleanup. It contains no private key,
admin config or issued token. No NetworkPolicy or running Pod claim is made.

`source-and-checks.json` connects the observed input digests to the source commit;
`manifest.json` lists hashes/lengths and snapshots. These prove saved consistency,
not log authenticity. Initial fixture setup failures are retained separately.
