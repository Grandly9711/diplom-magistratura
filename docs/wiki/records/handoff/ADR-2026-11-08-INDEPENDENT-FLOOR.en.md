# Independent floor authority and local checkpoint restore

<details>
<summary>In other languages</summary>

[Русский](ADR-2026-11-08-INDEPENDENT-FLOOR.ru.md) · **English** · [简体中文](ADR-2026-11-08-INDEPENDENT-FLOOR.zh-CN.md)

</details>

<a id="independent-floor-authority-and-local-checkpoint-restore"></a>

This slice adds a separately provisioned PostgreSQL floor authority, reached through explicit pinned mTLS. It is a different instance/storage/credential boundary from the consumer directory/config and the operation store. Restoring the consumer directory AND its old config cannot restore the authority's head. The authority itself, its primary storage/identity and its operator are trusted; rolling back/cloning that authority is outside this bounded profile.

The authority retains the exact public checkpoint head, not just a lower bound. Each normal operation locks the local file, freshly reads the authority, requires EXACT local/remote sequence+digest equality, authenticates state/outcome using the existing application, commits remote CAS(seq+1, previous digest, next bytes), then fsyncs the local head. Only confirmed exact replies can produce a result. There is no offline/static-floor fallback if authority access fails. This is an online fenced consumer profile, separate from the existing public-only commands.

The remote commit is deliberately first. A lost COMMIT reply, crash or local write failure may leave the authority ahead; that grants no result. Normal use then refuses. Explicit read-only recovery authenticates the remote envelopes and identity against the original external roots, and rolls the existing local head forward (never resets/initializes missing state). It reconfirms the authority after local persistence. Equal-sequence forks and local-ahead state refuse.

Scoped writer and recovery LOGIN/OID enrollments are distinct. Runtime cannot enroll/reset/delete/replace history or change service/incarnation/enrollment. Primary READ COMMITTED SQL gateways enforce CAS, immutable exact-byte history, monotonic checked time, stream/epoch/revision/status and sticky deny; no active refresh/restoration. SQL checks metadata, not root crypto: the consumer verifies actual signatures at use/recovery. A stolen DB writer can poison availability but cannot use a valid older active envelope to weaken a retained deny.

The authority stores only public heads; consumer credentials authorize floor operations only, not DB/KMS/Kubernetes effects or signatures. No new root private key is introduced. A successful verify remains absence exit 3/CISuccess=false; adopt/recover exit 0 are administrative persistence results. Multi-host HA, authority backup/restore fencing, key/root rotation, networking distribution and global unseen revocation are future protocols. General/independent audit remains deferred. One developer implements the change and performs self-review.

[Source document](../../../../handoff/ADR-2026-11-08-INDEPENDENT-FLOOR.md)
