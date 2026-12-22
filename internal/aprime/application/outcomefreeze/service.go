package outcomefreeze

import (
	"context"
	"slices"
	"time"

	obs "pipeline-tool/internal/aprime/application/observation"
	match "pipeline-tool/internal/aprime/application/observationmatch"
	preparation "pipeline-tool/internal/aprime/application/outcomepreparation"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
)

// Expected retains one caller command ID and independent CI/terminal context.
// CommandID is a recovery reference, not part of the immutable signed payload.
type Expected struct {
	CommandID string
	Outcome   preparation.Expected
}

// Registry is the SecurityOperator-owned mirror of the current outcome policy.
// Its version/epoch are independent of Witness trust. It grants no crypto trust.
type Registry struct {
	AuthorityID, ScopeID, ControlDomainID, BundleDigest, RootKeyDigest string
	Purpose, Status, KeyID, KeyRef, Algorithm, PublicKeyDigest         string
	Epoch, Revision                                                    int64
}

// Snapshot resolves the qualified proof and authority head under one RC lock
// set. Authority changes serialize through commit; no KMS call occurs here.
type Snapshot struct {
	Proof    preparation.Snapshot
	Registry Registry
	// IssuedAt reuses an existing payload's informational time, or the coherent
	// DB read time for a new proposal. Commit keeps that proposal time unchanged.
	IssuedAt time.Time
}

// Candidate owns exact unsigned payload and SHA-256 of it and its DSSE PAE.
// The root-verified Authority and its envelope are frozen into the Statement.
// Neither this public data nor a saved row can authorize a later Sign call.
type Candidate struct {
	Payload, AuthorityEnvelope        []byte
	PayloadDigest, SigningInputDigest string
	Authority                         Authority
	IssuedAt                          time.Time
}

// Receipt confirms one immutable payload COMMIT, or an exact historical replay.
// No signature/attestation is produced. CommandID is the canonical first command;
// a replay using a different ID recovers through AttemptID, not a new write.
type Receipt struct {
	CommandID, AttemptID, PayloadDigest, SigningInputDigest string
	AuthorityID                                             string
	AuthorityEpoch, AuthorityRevision                       int64
	StoredAt                                                time.Time
	Replayed                                                bool
}

// FrozenPayload is unverified historical storage data. Signing consumers must
// compare its exact bytes with newly rebuilt proof/context/authority through
// VerifyFrozen; neither its receipt nor saved digests grant KMS permission.
type FrozenPayload struct {
	Receipt
	PayloadType string
	Payload     []byte
}

// Ledger obtains parent/proof/trust/authority locks before check, then writes
// payload and its audit event atomically. Failed/uncertain COMMIT returns zero;
// no retry, KMS call or permission can follow a missing acknowledgement.
type Ledger interface {
	LoadOutcomeFreeze(context.Context, string, string) (Snapshot, error)
	CommitOutcomeFreeze(context.Context, Expected, string, func(context.Context, Snapshot) (Candidate, error)) (Receipt, error)
}

// Codec produces the full bounded v1 Statement from newly verified preparation
// and authority. It hashes exact payload and DSSE PAE, not reconstructed JSON.
type Codec interface {
	EncodeFrozen(preparation.Material, Authority, []byte, time.Time) (Candidate, error)
}

// Proposal keeps the exact preflight candidate privately. Only Prepare creates
// one; Commit must derive identical bytes again under the write transaction.
type Proposal struct {
	expected  Expected
	candidate Candidate
	valid     bool
}

// Details returns detached review data, never a signing capability.
func (p Proposal) Details() Candidate { return cloneCandidate(p.candidate) }

// Service joins separate rooted outcome authority with actual Witness/CI proof
// verification before an immutable freeze. It has no KMS or publication port.
type Service struct {
	ledger      Ledger
	verifier    obs.Verifier
	projection  match.Projection
	preparation preparation.Codec
	codec       Codec
	authority   AuthorityVerifier
	scope       obs.Scope
	trust       obs.Trust
	anchor      Anchor
	envelope    []byte
}

// New detaches explicit public roots, policy envelope and Witness trust without
// I/O. The signing-policy root must differ from the Witness signing key; actual
// signature/purpose/currentness checks occur on every preflight and commit.
func New(ledger Ledger, verifier obs.Verifier, projection match.Projection, prep preparation.Codec, codec Codec, authority AuthorityVerifier, scope obs.Scope, trust obs.Trust, anchor Anchor, envelope []byte) (*Service, error) {
	if ledger == nil || verifier == nil || projection == nil || prep == nil || codec == nil || authority == nil || len(envelope) == 0 || len(envelope) > 16384 || slices.Equal(anchor.RootPublicKey, trust.PublicKey) {
		return nil, ErrFreeze
	}
	anchor.RootPublicKey = slices.Clone(anchor.RootPublicKey)
	trust.PublicKey = slices.Clone(trust.PublicKey)
	return &Service{ledger, verifier, projection, prep, codec, authority, scope, trust, anchor, slices.Clone(envelope)}, nil
}

// Prepare authenticates the proposed authority and current terminal proof,
// deriving exact payload bytes. A proposal carries no write or signing grant.
func (s *Service) Prepare(ctx context.Context, e Expected) (Proposal, error) {
	if s == nil || ctx.Err() != nil || !id.MatchString(e.CommandID) {
		return Proposal{}, ErrFreeze
	}
	e.Outcome.Context = intake.CopyContext(e.Outcome.Context)
	e.Outcome.Work.Template = slices.Clone(e.Outcome.Work.Template)
	snapshot, err := s.ledger.LoadOutcomeFreeze(ctx, e.Outcome.FinalizationID, s.anchor.AuthorityID)
	if err != nil {
		return Proposal{}, err
	}
	issuedAt := snapshot.IssuedAt
	if issuedAt.IsZero() {
		issuedAt = snapshot.Proof.Current.Stored.Context.DatabaseNow
	}
	candidate, err := s.assess(ctx, e, snapshot, issuedAt)
	if err != nil {
		return Proposal{}, err
	}
	return Proposal{e, cloneCandidate(candidate), true}, nil
}

// Commit repeats actual authority/Witness/body/CI checks inside terminal locks.
// It accepts only the exact preflight bytes, with one immutable row per Attempt;
// a later authority/epoch change cannot replace or regenerate a frozen payload.
func (s *Service) Commit(ctx context.Context, p Proposal) (Receipt, error) {
	if s == nil || !p.valid || ctx.Err() != nil {
		return Receipt{}, ErrFreeze
	}
	return s.ledger.CommitOutcomeFreeze(ctx, p.expected, s.anchor.AuthorityID, func(ctx context.Context, locked Snapshot) (Candidate, error) {
		candidate, err := s.assess(ctx, p.expected, locked, p.candidate.IssuedAt)
		if err != nil || candidate.PayloadDigest != p.candidate.PayloadDigest || candidate.SigningInputDigest != p.candidate.SigningInputDigest || !slices.Equal(candidate.Payload, p.candidate.Payload) || !slices.Equal(candidate.AuthorityEnvelope, p.candidate.AuthorityEnvelope) {
			return Candidate{}, ErrFreeze
		}
		return candidate, nil
	})
}

// VerifyFrozen rebuilds expected bytes using a fresh coherent locked snapshot,
// actual authority/Witness crypto and independently retained CI context. It does
// no ledger I/O or write and never substitutes a newly serialized payload for the
// stored bytes: any poison/hash/context/authority mismatch returns zero material.
func (s *Service) VerifyFrozen(ctx context.Context, e Expected, live Snapshot, stored FrozenPayload) (Candidate, error) {
	if s == nil || ctx.Err() != nil || !id.MatchString(e.CommandID) || stored.AttemptID != e.Outcome.Work.AttemptID || stored.PayloadType != PayloadType || live.IssuedAt.IsZero() {
		return Candidate{}, ErrFreeze
	}
	c, err := s.assess(ctx, e, live, live.IssuedAt)
	if err != nil || c.PayloadDigest != stored.PayloadDigest || c.SigningInputDigest != stored.SigningInputDigest || !slices.Equal(c.Payload, stored.Payload) || c.Authority.Policy.AuthorityID != stored.AuthorityID || c.Authority.Policy.Epoch != stored.AuthorityEpoch || c.Authority.Policy.Revision != stored.AuthorityRevision {
		return Candidate{}, ErrFreeze
	}
	return c, nil
}

// proofReader supplies one captured absence proof to the preparation service during
// freeze. It lets the caller reapply the original verification rules to the snapshot
// already read in the freeze operation.
type proofReader struct{ proof preparation.Snapshot }

// ReadAbsenceOutcome returns the snapshot supplied by the enclosing freeze check. The
// outer store operation owns selection of the finalization and supplies the consistency
// boundary for that read.
func (r proofReader) ReadAbsenceOutcome(context.Context, string) (preparation.Snapshot, error) {
	return r.proof, nil
}

func (s *Service) assess(ctx context.Context, e Expected, snapshot Snapshot, issuedAt time.Time) (Candidate, error) {
	a, err := s.authority.VerifyAuthority(ctx, slices.Clone(s.envelope), s.anchor)
	if err != nil || ctx.Err() != nil || !a.valid(s.anchor, s.scope, e.Outcome.Context.Expected.ControlDomainID, snapshot.Proof.Current.Stored.Context.DatabaseNow) || registry(a) != snapshot.Registry {
		return Candidate{}, ErrFreeze
	}
	if issuedAt.IsZero() || issuedAt.After(snapshot.Proof.Current.Stored.Context.DatabaseNow) || issuedAt.Before(snapshot.Proof.Completion.FinalizedAt) || issuedAt.Before(a.Policy.NotBefore) || issuedAt.Before(a.Policy.IssuedAt) || !issuedAt.Before(a.Policy.NotAfter) {
		return Candidate{}, ErrFreeze
	}
	service, err := preparation.New(proofReader{snapshot.Proof}, s.verifier, s.projection, s.preparation, s.scope, s.trust)
	if err != nil {
		return Candidate{}, err
	}
	material, err := service.Prepare(ctx, e.Outcome)
	if err != nil {
		return Candidate{}, err
	}
	candidate, err := s.codec.EncodeFrozen(material, a, slices.Clone(s.envelope), issuedAt)
	if err != nil || ctx.Err() != nil || len(candidate.Payload) == 0 || len(candidate.Payload) > MaxPayloadBytes || !digest.MatchString(candidate.PayloadDigest) || !digest.MatchString(candidate.SigningInputDigest) {
		return Candidate{}, ErrFreeze
	}
	return cloneCandidate(candidate), nil
}

func registry(a Authority) Registry {
	p := a.Policy
	return Registry{p.AuthorityID, p.ScopeID, p.ControlDomainID, a.BundleDigest, a.RootKeyDigest, p.Purpose, p.Status, p.KeyID, p.KeyRef, p.Algorithm, p.PublicKeyDigest, p.Epoch, p.Revision}
}

func cloneCandidate(c Candidate) Candidate {
	c.Payload = slices.Clone(c.Payload)
	c.AuthorityEnvelope = slices.Clone(c.AuthorityEnvelope)
	c.Authority.Policy.PublicKeySPKI = slices.Clone(c.Authority.Policy.PublicKeySPKI)
	return c
}
