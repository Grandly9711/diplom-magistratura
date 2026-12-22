package observation_test

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"errors"
	"strings"
	"testing"
	"time"

	codec "pipeline-tool/internal/aprime/adapters/observationcrypto"
	obs "pipeline-tool/internal/aprime/application/observation"
)

const id = "00000000-0000-0000-0000-000000000001"

// store records fixture observations submitted by the witness and statuses recorded by
// the verifier. It supplies the configured challenge and saved bytes so each application
// port can be tested separately.
type store struct {
	info      obs.Context
	saved     obs.Stored
	submitted int
	statuses  []string
}

func (s *store) Load(context.Context, string, string) (obs.Context, error) { return s.info, nil }
func (s *store) Submit(_ context.Context, signed obs.Signed) (obs.Receipt, error) {
	s.submitted++
	s.saved.Signed = signed
	return s.saved.Receipt, nil
}
func (s *store) Read(context.Context, string) (obs.Stored, error) { return s.saved, nil }
func (s *store) Record(_ context.Context, _ obs.Stored, _ obs.Trust, status, reason string) error {
	s.statuses = append(s.statuses, status)
	return nil
}

// reader returns one prepared witness snapshot or error. Collection tests can distinguish
// failed acquisition from a later signature or persistence failure.
type reader struct {
	err      error
	snapshot obs.Snapshot
}

func (r reader) Read(context.Context, obs.Challenge) (obs.Snapshot, error) { return r.snapshot, r.err }
func fixture(t *testing.T) (*store, obs.Scope, obs.Trust, *codec.Signer, obs.Snapshot) {
	t.Helper()
	now := time.Now().UTC()
	pub, key, _ := ed25519.GenerateKey(rand.Reader)
	signer, _ := codec.NewSigner(id, key)
	h := codec.Digest([]byte("fixture"))
	scope := obs.Scope{StoreID: id, ClusterID: id, Namespace: "scope-a", Deployment: "app", Container: "app", EndpointDigest: h, LeafSPKIDigest: h}
	trust := obs.Trust{KeyID: id, Purpose: "observation_witness", PublicKey: pub, KeyDigest: codec.Digest(pub), BundleDigest: h, Epoch: 1, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	q := obs.Challenge{Version: obs.Version, StoreID: id, RequestID: id, OperationID: id, EffectID: id, AttemptID: id, ResourceID: id, ClusterID: id, APIGroup: "apps", APIResource: "deployments", Namespace: scope.Namespace, Name: scope.Deployment, Container: scope.Container, EndpointDigest: h, LeafSPKIDigest: h, Nonce: strings.Repeat("n", 64), TargetDigest: "declared-v1", ExecutorEpoch: 1, TrustEpoch: 1, IssuedAt: now.Add(-time.Second), ExpiresAt: now.Add(time.Minute)}
	info := obs.Context{Challenge: q, DatabaseNow: now, RequestState: "issued", BundleDigest: trust.BundleDigest, KeyID: id, KeyDigest: trust.KeyDigest, KeyStatus: "active", CurrentTrustEpoch: 1, MaxAgeMilliseconds: 60000}
	snap := obs.Snapshot{Presence: "absent", ResponseDigest: h, ObservedAt: now}
	s := &store{info: info, saved: obs.Stored{Context: info, Receipt: obs.Receipt{VerificationID: id, ReceivedAt: now}, Verdict: "currently_absent", Presence: "absent", ActualDigest: h}}
	signed, err := signer.Sign(context.Background(), obs.Message{Challenge: q, KeyID: id, Snapshot: snap})
	if err != nil {
		t.Fatal(err)
	}
	s.saved.Signed = signed
	return s, scope, trust, signer, snap
}
func TestReadErrorNeverSubmits(t *testing.T) {
	s, scope, trust, signer, snap := fixture(t)
	c, e := obs.NewCollector(s, reader{errors.New("timeout"), snap}, signer, scope, trust)
	if e != nil {
		t.Fatal(e)
	}
	if _, e = c.Collect(context.Background(), id); e == nil || s.submitted != 0 {
		t.Fatal("failed read submitted evidence")
	}
}
func TestChallengeAdmission(t *testing.T) {
	for _, fault := range []string{"request", "expired", "replay", "epoch", "bundle", "key", "scope", "pin"} {
		t.Run(fault, func(t *testing.T) {
			s, scope, trust, signer, snap := fixture(t)
			switch fault {
			case "request":
				s.info.Challenge.RequestID = "00000000-0000-0000-0000-000000000002"
			case "expired":
				s.info.DatabaseNow = s.info.Challenge.ExpiresAt
			case "replay":
				s.info.RequestState = "answered"
			case "epoch":
				s.info.CurrentTrustEpoch++
			case "bundle":
				s.info.BundleDigest = codec.Digest([]byte("other"))
			case "key":
				s.info.KeyStatus = "revoked"
			case "scope":
				s.info.Challenge.Namespace = "other"
			case "pin":
				s.info.Challenge.LeafSPKIDigest = codec.Digest([]byte("other"))
			}
			c, e := obs.NewCollector(s, reader{snapshot: snap}, signer, scope, trust)
			if e != nil {
				t.Fatal(e)
			}
			if _, e = c.Collect(context.Background(), id); e == nil || s.submitted != 0 {
				t.Fatal("inadmissible challenge submitted")
			}
		})
	}
}
func TestEverySignedBinding(t *testing.T) {
	// Signatures remain mathematically valid. Each independently altered binding
	// must nevertheless be classified invalid against the saved DB challenge.
	faults := map[string]func(*obs.Message){
		"request": func(m *obs.Message) { m.Challenge.RequestID = "00000000-0000-0000-0000-000000000002" },
		"nonce":   func(m *obs.Message) { m.Challenge.Nonce += "x" }, "attempt": func(m *obs.Message) { m.Challenge.AttemptID = "00000000-0000-0000-0000-000000000002" },
		"effect": func(m *obs.Message) { m.Challenge.EffectID = "00000000-0000-0000-0000-000000000002" }, "cluster": func(m *obs.Message) { m.Challenge.ClusterID = "00000000-0000-0000-0000-000000000002" },
		"epoch": func(m *obs.Message) { m.Challenge.ExecutorEpoch++ }, "uid": func(m *obs.Message) { m.Snapshot.UID = "foreign" }, "digest": func(m *obs.Message) { m.Snapshot.ResponseDigest = codec.Digest([]byte("foreign")) },
	}
	for name, fault := range faults {
		t.Run(name, func(t *testing.T) {
			s, scope, trust, signer, _ := fixture(t)
			m := s.saved.Signed.Message
			fault(&m)
			s.saved.Signed, _ = signer.Sign(context.Background(), m)
			c, e := obs.NewChecker(s, codec.Verifier{}, scope, trust)
			if e != nil {
				t.Fatal(e)
			}
			status, e := c.Check(context.Background(), id)
			if e == nil || status != "invalid" || len(s.statuses) != 1 || s.statuses[0] != "invalid" {
				t.Fatalf("foreign binding accepted: %s %v %v", status, e, s.statuses)
			}
		})
	}
}
func TestExactBytesBeforeValid(t *testing.T) {
	for _, fault := range []string{"valid", "tampered", "stale", "tamperedAndStale"} {
		t.Run(fault, func(t *testing.T) {
			s, scope, trust, _, _ := fixture(t)
			expected := "valid"
			if strings.HasPrefix(fault, "tampered") {
				s.saved.Signed.Envelope[0] ^= 1
				expected = "invalid"
			}
			if fault == "stale" || fault == "tamperedAndStale" {
				s.saved.Context.DatabaseNow = s.saved.Receipt.ReceivedAt.Add(61 * time.Second)
				if expected == "valid" {
					expected = "unverifiable"
				}
			}
			c, e := obs.NewChecker(s, codec.Verifier{}, scope, trust)
			if e != nil {
				t.Fatal(e)
			}
			status, e := c.Check(context.Background(), id)
			if status != expected || (e == nil) != (expected == "valid") || len(s.statuses) != 1 || s.statuses[0] != expected {
				t.Fatalf("wrong check: %s %v %v", status, e, s.statuses)
			}
		})
	}
}

// Witness wall time is informational in collection v1. Neither a future clock
// nor an old clock may extend freshness measured from the authoritative receipt.
func TestWitnessClockCannotRefreshReceipt(t *testing.T) {
	for _, year := range []int{2000, 5000} {
		s, scope, trust, signer, snap := fixture(t)
		snap.ObservedAt = time.Date(year, 1, 1, 0, 0, 0, 0, time.UTC)
		s.saved.Signed, _ = signer.Sign(context.Background(), obs.Message{Challenge: s.info.Challenge, KeyID: trust.KeyID, Snapshot: snap})
		s.saved.Context.DatabaseNow = s.saved.Receipt.ReceivedAt.Add(61 * time.Second)
		checker, err := obs.NewChecker(s, codec.Verifier{}, scope, trust)
		if err != nil {
			t.Fatal(err)
		}
		status, err := checker.Check(context.Background(), id)
		if status != "unverifiable" || err == nil {
			t.Fatalf("Witness year %d overrode receipt freshness: %s %v", year, status, err)
		}
	}
}
