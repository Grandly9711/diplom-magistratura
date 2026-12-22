# Reconstructing the initial architecture

<details>
<summary>In other languages</summary>

[Русский](README-HANDOFF.md) · **English** · [简体中文](README-HANDOFF.zh-CN.md)

</details>

[Overview](../README.en.md) · [Module directory](../docs/wiki/modules.en.md)

The historical guide connects the surviving CLI snapshot, database reconstruction and GitOps decisions. Its date and revision determine which commands apply.

**How to interpret the result**

Use the recorded commit to replay an experiment. Use the current package and migration catalogues for new development.

**Objects and fields**

| Element | How to read it |
|---|---|
| Decision owner | A command receives only the authority assigned to its role. The architecture diagram locates the requester, witness and result consumer separately. |
| Revision and supporting evidence | A design decision describes a requirement. Code and a versioned protocol record establish its implementation status. |

Implementation · [ADR-2026-10-22-PACKAGE-LAYOUT.md](../docs/wiki/records/handoff/ADR-2026-10-22-PACKAGE-LAYOUT.en.md)

Check or fixture · [ARCHIVE.md](ARCHIVE.en.md)

[Definitions](../docs/wiki/entities.en.md#identifiers) · [Algorithm](../docs/wiki/workflows.en.md#layers)

<a id="record"></a>

<a id="передача-основному-агенту--28092026"></a>

## Transfer to the main agent - 28.09.2026

29.09.2026 Update: 13.09’s working v1 and the previous Git story are lost. The new [`AGENT-KICKOFF.md`](ARCHIVE.en.md#agent-kickoff.md) (`03-AGENT-KICKOFF.md` in the overall package) lists the current order: red test → M0.2 without two `update-context` → new green Git baseline → separate reconstruction of SQL. If there is a contradiction between the old task and the current order, apply this order. The `diplom.zip` Archive is the last snapshot of the code.

Start with `ADR-2026-09-29-GITOPS-SCALE.md`, `ADR-2026-09-29-ATTESTATION-INTEROP.md`, and `03-AGENT-KICKOFF.md` from the shared package (or [`AGENT-KICKOFF.md`](ARCHIVE.en.md#agent-kickoff.md) next to this folder), then `ADR.md`, `AGENT-CONTEXT.md`, `BRIEF-FOR-MAIN-AGENT.md`, and `ARCHITECTURE-REPORT.md`. The new ADR translates the Argo CD /CRD and horizontal scaling from the old `FUTURE/OUT` to the mandatory **Product Purpose After Diploma**, and also defines the GitOps diploma vertical. Neither integration nor HA has been implemented yet. A single-node THESIS run is only allowed as a profile; a new SQL circuit cannot be made a global singleton. The new ADR attestation takes the in-tototo Statement/v1+DSSE and the name `ObservationWitness`; the old SQL `witness_*` and historical charts are preserved, and ready-made compatibility with Archivista/Chainloop has yet to be tested. The `witness-signature-check-2026-09-28/` folder contains SQL migrations, tests and a strict script. Its `BRIEF-FOR-MAIN-AGENT.md` is a historical copy; apply the updated file next to this README.

The boundary of the tested: PostgreSQL 16.13, 11/11 and 22/22, three mutants - on the snapshot scheme 12.09. The v1 from 13.09 is not available in this kit. Go - signature verification, Executor PEP, `finalize_attempt(attempt_id, proof_ref)` and `VerifiedOutcomeAttestation` remain TARGET. Do not consider the SQL set as a ready-made migration to the working v1.
