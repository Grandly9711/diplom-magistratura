package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/ed25519"
	"crypto/elliptic"
	"crypto/x509"
	"encoding/base64"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
)

// freezeLedger supplies explicit transaction snapshots and an atomic in-memory
// payload slot. It proves no PostgreSQL locking/COMMIT behavior; live cases do.
type freezeLedger struct {
	snapshot freeze.Snapshot
	saved    freeze.Candidate
	receipt  freeze.Receipt
	writes   int
	err      error
}

func (l *freezeLedger) LoadOutcomeFreeze(context.Context, string, string) (freeze.Snapshot, error) {
	return l.snapshot, l.err
}
func (l *freezeLedger) CommitOutcomeFreeze(ctx context.Context, e freeze.Expected, _ string, check func(context.Context, freeze.Snapshot) (freeze.Candidate, error)) (freeze.Receipt, error) {
	if l.err != nil {
		return freeze.Receipt{}, l.err
	}
	c, err := check(ctx, l.snapshot)
	if err != nil {
		return freeze.Receipt{}, err
	}
	if l.writes > 0 {
		if !bytes.Equal(c.Payload, l.saved.Payload) {
			return freeze.Receipt{}, freeze.ErrFreeze
		}
		r := l.receipt
		r.Replayed = true
		return r, nil
	}
	l.saved = c
	l.writes++
	p := c.Authority.Policy
	l.receipt = freeze.Receipt{CommandID: e.CommandID, AttemptID: e.Outcome.Work.AttemptID, PayloadDigest: c.PayloadDigest, SigningInputDigest: c.SigningInputDigest, AuthorityID: p.AuthorityID, AuthorityEpoch: p.Epoch, AuthorityRevision: p.Revision, StoredAt: l.snapshot.Proof.Current.Stored.Context.DatabaseNow}
	return l.receipt, nil
}

func mirror(a freeze.Authority) freeze.Registry {
	p := a.Policy
	return freeze.Registry{AuthorityID: p.AuthorityID, ScopeID: p.ScopeID, ControlDomainID: p.ControlDomainID, BundleDigest: a.BundleDigest, RootKeyDigest: a.RootKeyDigest, Purpose: p.Purpose, Status: p.Status, KeyID: p.KeyID, KeyRef: p.KeyRef, Algorithm: p.Algorithm, PublicKeyDigest: p.PublicKeyDigest, Epoch: p.Epoch, Revision: p.Revision}
}

func frozenFixture(t *testing.T) (*fixture, *freezeLedger, *freeze.Service, freeze.Expected, freeze.Anchor, []byte, freeze.Policy) {
	t.Helper()
	f, r, _, e := outcomeFixture(t)
	now := r.snapshot.Current.Stored.Context.DatabaseNow
	root := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{21}, 32))
	pub := root.Public().(ed25519.PublicKey)
	x, y := elliptic.P256().ScalarBaseMult([]byte{19})
	spki, err := x509.MarshalPKIXPublicKey(&ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y})
	if err != nil {
		t.Fatal(err)
	}
	p := freeze.Policy{Version: freeze.AuthorityVersion, AuthorityID: "ffffffff-1111-1111-1111-111111111111", ControlDomainID: e.Context.Expected.ControlDomainID, ScopeID: "aaaa0000-1111-1111-1111-111111111111", Scope: f.scope, Purpose: freeze.Purpose, Status: "active", Epoch: 9, Revision: 1, KeyID: "bbbb0000-1111-1111-1111-111111111111", KeyRef: "kms://fixture/outcome-key/versions/1", Algorithm: freeze.Algorithm, PublicKeySPKI: spki, PublicKeyDigest: outcomecrypto.Digest(spki), PredicateType: freeze.PredicateType, IssuedAt: now.Add(-time.Second), NotBefore: now.Add(-time.Hour), NotAfter: now.Add(30 * time.Minute)}
	payload, _ := json.Marshal(p)
	envelope, err := dsse.Sign(context.Background(), freeze.AuthorityPayloadType, payload, "untrusted-root-hint", root)
	if err != nil {
		t.Fatal(err)
	}
	a := freeze.Anchor{AuthorityID: p.AuthorityID, ScopeID: p.ScopeID, ControlDomainID: p.ControlDomainID, BundleDigest: outcomecrypto.Digest(envelope), RootKeyDigest: outcomecrypto.Digest(pub), MinimumEpoch: 9, MinimumRevision: 1, RootNotBefore: now.Add(-time.Hour), RootNotAfter: now.Add(time.Hour), RootPublicKey: pub}
	verified, err := (outcomecrypto.Verifier{}).VerifyAuthority(context.Background(), envelope, a)
	if err != nil {
		t.Fatal(err)
	}
	l := &freezeLedger{snapshot: freeze.Snapshot{Proof: r.snapshot, Registry: mirror(verified)}}
	s, err := freeze.New(l, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, outcomecodec.Codec{}, outcomecrypto.Verifier{}, f.scope, f.trust, a, envelope)
	if err != nil {
		t.Fatal(err)
	}
	return f, l, s, freeze.Expected{CommandID: "cccc0000-1111-1111-1111-111111111111", Outcome: e}, a, envelope, p
}

func TestFreezeExactPayloadAndPAEBeforeAnySigner(t *testing.T) {
	_, l, s, e, _, _, _ := frozenFixture(t)
	proposal, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	if l.writes != 0 {
		t.Fatal("preflight wrote payload")
	}
	c := proposal.Details()
	pae, err := dsse.PAE(freeze.PayloadType, c.Payload)
	if err != nil || c.PayloadDigest != outcomecrypto.Digest(c.Payload) || c.SigningInputDigest != outcomecrypto.Digest(pae) || c.SigningInputDigest == c.PayloadDigest {
		t.Fatal("frozen DSSE signing input differs from exact PAE")
	}
	golden, err := os.ReadFile(filepath.Join("testdata", "frozen-outcome.json"))
	if err != nil || !bytes.Equal(bytes.TrimSpace(golden), c.Payload) {
		t.Fatalf("frozen statement golden mismatch: %v; got %s", err, c.Payload)
	}
	c.Payload[0] ^= 1 // caller cannot change the opaque proposal
	r, err := s.Commit(context.Background(), proposal)
	if err != nil || r.Replayed || l.writes != 1 || !bytes.Equal(l.saved.Payload, proposal.Details().Payload) {
		t.Fatal("exact freeze refused", r, err)
	}
	r, err = s.Commit(context.Background(), proposal)
	if err != nil || !r.Replayed || l.writes != 1 {
		t.Fatal("freeze replay created another payload", r, err)
	}
	if _, err = s.Commit(context.Background(), freeze.Proposal{}); err == nil {
		t.Fatal("zero proposal committed")
	}
}

func TestFreezeRechecksLockedAuthorityAndProof(t *testing.T) {
	for _, fault := range []string{"authority-epoch", "authority-revision", "authority-bundle", "authority-purpose", "authority-status", "authority-key", "actual-Witness-signature", "CI-context", "expired-proof", "reader-error"} {
		t.Run(fault, func(t *testing.T) {
			_, l, s, e, _, _, _ := frozenFixture(t)
			p, err := s.Prepare(context.Background(), e)
			if err != nil {
				t.Fatal("positive preflight", err)
			}
			switch fault {
			case "authority-epoch":
				l.snapshot.Registry.Epoch++
			case "authority-revision":
				l.snapshot.Registry.Revision++
			case "authority-bundle":
				l.snapshot.Registry.BundleDigest = outcomecrypto.Digest([]byte("other bundle"))
			case "authority-purpose":
				l.snapshot.Registry.Purpose = "observation_witness"
			case "authority-status":
				l.snapshot.Registry.Status = "revoked"
			case "authority-key":
				l.snapshot.Registry.PublicKeyDigest = outcomecrypto.Digest([]byte("other key"))
			case "actual-Witness-signature":
				l.snapshot.Proof.Current.Stored.Signed.Envelope = []byte(`{"payloadType":"wrong"}`)
			case "CI-context":
				l.snapshot.Proof.Context.Expected.ClientRequestID = "foreign"
			case "expired-proof":
				l.snapshot.Proof.Current.Stored.Context.DatabaseNow = l.snapshot.Proof.Current.Stored.Context.Challenge.ExpiresAt
			case "reader-error":
				l.err = errors.New("current context unavailable")
			}
			if r, err := s.Commit(context.Background(), p); err == nil || r.AttemptID != "" || l.writes != 0 {
				t.Fatalf("changed locked freeze accepted: %s %v", fault, err)
			}
		})
	}
}

func TestFreezeKeepsFirstIssuedAtAcrossCommitAndRetry(t *testing.T) {
	_, l, s, e, _, _, _ := frozenFixture(t)
	p, err := s.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	l.snapshot.Proof.Current.Stored.Context.DatabaseNow = l.snapshot.Proof.Current.Stored.Context.DatabaseNow.Add(time.Second)
	if _, err = s.Commit(context.Background(), p); err != nil {
		t.Fatal("commit changed proposal time", err)
	}
	l.snapshot.IssuedAt = p.Details().IssuedAt
	l.snapshot.Proof.Current.Stored.Context.DatabaseNow = l.snapshot.Proof.Current.Stored.Context.DatabaseNow.Add(time.Second)
	retry, err := s.Prepare(context.Background(), e)
	if err != nil || !bytes.Equal(p.Details().Payload, retry.Details().Payload) {
		t.Fatal("retry regenerated issuedAt or payload", err)
	}
	if r, err := s.Commit(context.Background(), retry); err != nil || !r.Replayed || l.writes != 1 {
		t.Fatal("retry did not use immutable slot", err)
	}
}

func TestOutcomeAuthorityActualRootSignatureAndPolicy(t *testing.T) {
	for _, fault := range []string{"root-signature", "root-pin", "SPKI", "purpose", "revoked", "floor", "scope", "root-expired", "key-expired"} {
		t.Run(fault, func(t *testing.T) {
			f, l, _, e, a, envelope, policy := frozenFixture(t)
			switch fault {
			case "root-signature":
				var frame map[string]any
				_ = json.Unmarshal(envelope, &frame)
				signature := frame["signatures"].([]any)[0].(map[string]any)
				b, _ := base64.StdEncoding.DecodeString(signature["sig"].(string))
				b[0] ^= 1
				signature["sig"] = base64.StdEncoding.EncodeToString(b)
				envelope, _ = json.Marshal(frame)
				a.BundleDigest = outcomecrypto.Digest(envelope)
			case "root-pin":
				a.RootPublicKey = ed25519.NewKeyFromSeed(bytes.Repeat([]byte{22}, 32)).Public().(ed25519.PublicKey)
				a.RootKeyDigest = outcomecrypto.Digest(a.RootPublicKey)
			case "SPKI":
				policy.PublicKeySPKI = []byte("not a public SPKI")
				policy.PublicKeyDigest = outcomecrypto.Digest(policy.PublicKeySPKI)
			case "purpose":
				policy.Purpose = "observation_witness"
			case "revoked":
				policy.Status = "revoked"
			case "floor":
				a.MinimumEpoch++
			case "scope":
				policy.Scope.Namespace = "other-ns"
			case "root-expired":
				a.RootNotAfter = l.snapshot.Proof.Current.Stored.Context.DatabaseNow
			case "key-expired":
				policy.NotAfter = l.snapshot.Proof.Current.Stored.Context.DatabaseNow
			}
			if fault != "root-signature" && fault != "root-pin" {
				payload, _ := json.Marshal(policy)
				root := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{21}, 32))
				envelope, _ = dsse.Sign(context.Background(), freeze.AuthorityPayloadType, payload, "hint", root)
				a.BundleDigest = outcomecrypto.Digest(envelope)
			}
			// Mirror even hostile signed policy metadata so the actual authority
			// checks, rather than a convenient DB-label mismatch, must refuse.
			l.snapshot.Registry = mirror(freeze.Authority{Policy: policy, BundleDigest: a.BundleDigest, RootKeyDigest: a.RootKeyDigest})
			s, err := freeze.New(l, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, outcomecodec.Codec{}, outcomecrypto.Verifier{}, f.scope, f.trust, a, envelope)
			if err != nil {
				t.Fatal(err)
			}
			if p, err := s.Prepare(context.Background(), e); err == nil || len(p.Details().Payload) != 0 {
				t.Fatalf("untrusted outcome authority accepted: %s", fault)
			}
		})
	}
}
