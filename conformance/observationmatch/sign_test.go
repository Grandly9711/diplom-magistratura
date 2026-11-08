package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"math/big"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
)

// signLedger is an explicit unit transaction model. It preserves write-ahead
// charges across simulated failures; real SQL/COMMIT/network faults are separate.
type signLedger struct {
	snapshot                          signing.Snapshot
	seen                              map[string]bool
	result                            signing.Result
	events                            int
	markerLoss, acceptLoss, lateFault bool
	refreshFault                      bool
}

func (l *signLedger) BeginOutcomeSigning(ctx context.Context, e signing.Expected, _ string, check func(context.Context, signing.Snapshot) error) (signing.Start, error) {
	if err := check(ctx, l.snapshot); err != nil {
		return signing.Start{}, err
	}
	if len(l.snapshot.Envelope) > 0 {
		return signing.Start{CommandID: e.CommandID, Envelope: bytes.Clone(l.snapshot.Envelope)}, nil
	}
	if l.seen[e.CommandID] || l.snapshot.RoundsUsed >= l.snapshot.RoundsLimit {
		return signing.Start{}, signing.ErrSigning
	}
	l.seen[e.CommandID] = true
	l.snapshot.RoundsUsed++
	if l.markerLoss {
		return signing.Start{}, errors.New("lost marker COMMIT")
	}
	return signing.Start{New: true, CommandID: e.CommandID}, nil
}
func (l *signLedger) CompleteOutcomeSigning(ctx context.Context, e signing.Expected, _ string, run func(context.Context, signing.Snapshot, func(context.Context) (signing.Snapshot, error)) ([]byte, error)) (signing.Result, error) {
	b, err := run(ctx, l.snapshot, func(context.Context) (signing.Snapshot, error) {
		if l.refreshFault {
			return signing.Snapshot{}, signing.ErrSigning
		}
		return l.snapshot, nil
	})
	if err != nil {
		return signing.Result{}, err
	}
	if l.lateFault {
		return signing.Result{}, errors.New("late acceptance event failure")
	}
	if len(l.snapshot.Envelope) > 0 {
		r := l.result
		r.Replayed = true
		return r, nil
	}
	l.snapshot.Envelope = bytes.Clone(b)
	l.events++
	l.result = signing.Result{CommandID: e.CommandID, AttemptID: e.Outcome.Work.AttemptID, PayloadDigest: l.snapshot.Frozen.PayloadDigest, EnvelopeDigest: outcomecrypto.Digest(b), StoredAt: l.snapshot.Context.Proof.Current.Stored.Context.DatabaseNow, Envelope: bytes.Clone(b)}
	if l.acceptLoss {
		return signing.Result{}, errors.New("lost accepted-envelope COMMIT")
	}
	return l.result, nil
}

// unitKMS signs for real with a deterministic fixture P-256 key, but models only
// the two contact boundaries. It is never evidence of a remote KMS or TLS server.
type unitKMS struct {
	reference       string
	l               *signLedger
	contacts, signs int
	fault           string
	inputs          []string
	grantReused     bool
}

func (k *unitKMS) KeyRef() string { return k.reference }
func (k *unitKMS) Sign(ctx context.Context, c signing.AuthorizedSigning) ([]byte, error) {
	w, check, err := c.Claim()
	if err != nil {
		return nil, err
	}
	if _, _, err = c.Claim(); err == nil {
		k.grantReused = true
		return nil, errors.New("copied KMS grant reused")
	}
	if k.fault == "before-metadata" {
		k.l.refreshFault = true
	}
	if err = check(ctx); err != nil {
		return nil, err
	}
	k.contacts++
	if k.fault == "before-sign" {
		k.l.refreshFault = true
	}
	if err = check(ctx); err != nil {
		return nil, err
	}
	k.contacts++
	k.signs++
	k.inputs = append(k.inputs, w.SigningInputDigest)
	if k.fault == "lost-response" {
		return nil, errors.New("KMS response lost")
	}
	hash, err := hex.DecodeString(w.SigningInputDigest[7:])
	if err != nil {
		return nil, err
	}
	d := int64(19)
	if k.fault == "wrong-key" {
		d = 20
	}
	x, y := elliptic.P256().ScalarBaseMult(big.NewInt(d).Bytes())
	key := &ecdsa.PrivateKey{PublicKey: ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y}, D: big.NewInt(d)}
	if k.fault == "bad-DER" {
		return []byte("invalid DER"), nil
	}
	return ecdsa.SignASN1(rand.Reader, key, hash)
}

func signedFixture(t *testing.T) (*signLedger, *unitKMS, *signing.Service, signing.Expected) {
	t.Helper()
	_, fl, checks, e, _, _, _ := frozenFixture(t)
	p, err := checks.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	if _, err = checks.Commit(context.Background(), p); err != nil {
		t.Fatal(err)
	}
	fl.snapshot.IssuedAt = p.Details().IssuedAt
	l := &signLedger{snapshot: signing.Snapshot{Context: fl.snapshot, Frozen: freeze.FrozenPayload{Receipt: fl.receipt, PayloadType: freeze.PayloadType, Payload: bytes.Clone(fl.saved.Payload)}, RoundsLimit: 3}, seen: map[string]bool{}}
	k := &unitKMS{reference: fl.saved.Authority.Policy.KeyRef, l: l}
	s, err := signing.New(l, checks, outcomecrypto.Verifier{}, k, fl.saved.Authority.Policy.AuthorityID)
	if err != nil {
		t.Fatal(err)
	}
	return l, k, s, e
}

func TestKMSMarkerAndFrozenProofPrecedeAllContacts(t *testing.T) {
	for _, fault := range []string{"poisoned-payload", "authority", "Witness-signature", "CI-context", "budget", "used-marker", "marker-COMMIT-loss"} {
		t.Run(fault, func(t *testing.T) {
			l, k, s, e := signedFixture(t)
			switch fault {
			case "poisoned-payload":
				l.snapshot.Frozen.Payload[0] ^= 1
			case "authority":
				l.snapshot.Context.Registry.Status = "revoked"
			case "Witness-signature":
				l.snapshot.Context.Proof.Current.Stored.Signed.Envelope = []byte(`{"bad":true}`)
			case "CI-context":
				l.snapshot.Context.Proof.Context.Expected.ClientRequestID = "foreign"
			case "budget":
				l.snapshot.RoundsLimit = 0
			case "used-marker":
				l.seen[e.CommandID] = true
			case "marker-COMMIT-loss":
				l.markerLoss = true
			}
			if r, err := s.Sign(context.Background(), e); err == nil || len(r.Envelope) > 0 || k.contacts != 0 || l.events != 0 {
				t.Fatalf("unqualified KMS contact: %s calls=%d err=%v", fault, k.contacts, err)
			}
		})
	}
}

func TestKMSActualEnvelopeAndExactAcceptedReplay(t *testing.T) {
	l, k, s, e := signedFixture(t)
	r, err := s.Sign(context.Background(), e)
	if err != nil || len(r.Envelope) == 0 || k.signs != 1 || k.contacts != 2 || l.events != 1 || l.snapshot.RoundsUsed != 1 {
		t.Fatal(r, err, k.signs, l.events)
	}
	first := bytes.Clone(r.Envelope)
	r, err = s.Sign(context.Background(), e)
	if err != nil || !r.Replayed || !bytes.Equal(first, r.Envelope) || k.contacts != 2 || l.events != 1 {
		t.Fatal("accepted replay changed bytes or contacted KMS", err)
	}
	var frame map[string]any
	_ = json.Unmarshal(r.Envelope, &frame)
	frame["signatures"].([]any)[0].(map[string]any)["keyid"] = "attacker-hint"
	hint, _ := json.Marshal(frame)
	c := freeze.Candidate{Payload: l.snapshot.Frozen.Payload, PayloadDigest: l.snapshot.Frozen.PayloadDigest, SigningInputDigest: l.snapshot.Frozen.SigningInputDigest}
	// Extracted authority metadata is used only in this fixture; production uses
	// the independent root verifier before calling VerifyEnvelope.
	var payload struct {
		Predicate struct {
			Authority freeze.Authority `json:"outcomeAuthority"`
		}
	}
	_ = json.Unmarshal(c.Payload, &payload)
	c.Authority = payload.Predicate.Authority
	if (outcomecrypto.Verifier{}).VerifyEnvelope(context.Background(), c, hint) != nil {
		t.Fatal("unauthenticated keyid selected authority")
	}
}

func TestKMSOpaqueGrantRefusesCopies(t *testing.T) {
	if _, _, err := (signing.AuthorizedSigning{}).Claim(); err == nil {
		t.Fatal("zero KMS grant accepted")
	}
	_, k, s, e := signedFixture(t)
	_, err := s.Sign(context.Background(), e)
	if k.grantReused {
		t.Fatal("copied KMS grant reused")
	}
	if err != nil {
		t.Fatal("single-use signing failed", err)
	}
}

func TestKMSEnvelopeCryptoRefusesPoisonedAcceptedRows(t *testing.T) {
	l, k, s, e := signedFixture(t)
	r, err := s.Sign(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	var frame map[string]any
	_ = json.Unmarshal(r.Envelope, &frame)
	entry := frame["signatures"].([]any)[0].(map[string]any)
	b, _ := base64.StdEncoding.DecodeString(entry["sig"].(string))
	b[len(b)-1] ^= 1
	entry["sig"] = base64.StdEncoding.EncodeToString(b)
	l.snapshot.Envelope, _ = json.Marshal(frame)
	before := k.contacts
	if r, err := s.Sign(context.Background(), e); err == nil || len(r.Envelope) > 0 || k.contacts != before {
		t.Fatal("forged accepted label replaced actual envelope signature")
	}
}

func TestKMSPostHandshakeChecksBeforeEachRequest(t *testing.T) {
	for _, fault := range []string{"before-metadata", "before-sign"} {
		t.Run(fault, func(t *testing.T) {
			l, k, s, e := signedFixture(t)
			k.fault = fault
			_, err := s.Sign(context.Background(), e)
			want := 0
			if fault == "before-sign" {
				want = 1
			}
			if err == nil || k.contacts != want || k.signs != 0 || l.events != 0 {
				t.Fatalf("post-handshake refusal missing: %s calls=%d", fault, k.contacts)
			}
		})
	}
}

func TestKMSFailuresPreservePayloadAndConservativeCharge(t *testing.T) {
	for _, fault := range []string{"lost-response", "wrong-key", "bad-DER", "late-audit", "accept-COMMIT-loss"} {
		t.Run(fault, func(t *testing.T) {
			l, k, s, e := signedFixture(t)
			payload := bytes.Clone(l.snapshot.Frozen.Payload)
			k.fault = fault
			l.lateFault = fault == "late-audit"
			l.acceptLoss = fault == "accept-COMMIT-loss"
			r, err := s.Sign(context.Background(), e)
			if err == nil || len(r.Envelope) > 0 || !bytes.Equal(payload, l.snapshot.Frozen.Payload) || l.snapshot.RoundsUsed != 1 {
				t.Fatal("uncertain KMS outcome returned success or changed payload", fault, err)
			}
			before := k.contacts
			k.fault = ""
			l.lateFault = false
			l.acceptLoss = false
			if fault == "accept-COMMIT-loss" {
				r, err = s.Sign(context.Background(), e)
				if err != nil || !r.Replayed || k.contacts != before || l.events != 1 {
					t.Fatal("lost acceptance not recovered without KMS", err)
				}
				return
			}
			if _, err = s.Sign(context.Background(), e); err == nil || k.contacts != before {
				t.Fatal("uncertain marker replay contacted KMS")
			}
			e.CommandID = "dddd0000-1111-1111-1111-111111111111"
			r, err = s.Sign(context.Background(), e)
			if err != nil || len(r.Envelope) == 0 || l.snapshot.RoundsUsed != 2 || l.events != 1 || !bytes.Equal(payload, l.snapshot.Frozen.Payload) || len(k.inputs) != 2 || k.inputs[0] != k.inputs[1] {
				t.Fatal("explicit KMS retry regenerated content or lost budget", fault, err)
			}
		})
	}
}

func TestKMSSignatureRefusesExpiryBeforeAccept(t *testing.T) {
	l, k, s, e := signedFixture(t)
	l.snapshot.Context.Proof.Current.Stored.Context.DatabaseNow = l.snapshot.Context.Proof.Current.Stored.Context.DatabaseNow.Add(61 * time.Second)
	if _, err := s.Sign(context.Background(), e); err == nil || k.contacts != 0 {
		t.Fatal("expired proof signed")
	}
}

func TestKMSEnvelopeWireAndAuthenticatedBytes(t *testing.T) {
	l, _, s, e := signedFixture(t)
	r, err := s.Sign(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	var payload struct {
		Predicate struct {
			Authority freeze.Authority `json:"outcomeAuthority"`
		}
	}
	if json.Unmarshal(l.snapshot.Frozen.Payload, &payload) != nil {
		t.Fatal("fixture payload")
	}
	c := freeze.Candidate{Payload: bytes.Clone(l.snapshot.Frozen.Payload), PayloadDigest: r.PayloadDigest, SigningInputDigest: l.snapshot.Frozen.SigningInputDigest, Authority: payload.Predicate.Authority}
	v := outcomecrypto.Verifier{}
	for _, variant := range []string{"std", "raw-std", "url", "raw-url", "unknown", "two-signatures"} {
		t.Run(variant, func(t *testing.T) {
			var frame map[string]any
			_ = json.Unmarshal(r.Envelope, &frame)
			sig := frame["signatures"].([]any)[0].(map[string]any)
			encoding := base64.StdEncoding
			switch variant {
			case "raw-std":
				encoding = base64.RawStdEncoding
			case "url":
				encoding = base64.URLEncoding
			case "raw-url":
				encoding = base64.RawURLEncoding
			case "unknown":
				frame["extension"] = map[string]any{"note": "metadata grants nothing"}
				sig["keyid"] = "untrusted"
			case "two-signatures":
				frame["signatures"] = []any{map[string]any{"sig": "YQ==", "keyid": "wrong"}, sig}
			}
			frame["payload"] = encoding.EncodeToString(c.Payload)
			b, _ := base64.StdEncoding.DecodeString(sig["sig"].(string))
			sig["sig"] = encoding.EncodeToString(b)
			wire, _ := json.Marshal(frame)
			if v.VerifyEnvelope(context.Background(), c, wire) != nil {
				t.Fatal("valid DSSE wire variant rejected", variant)
			}
		})
	}
	for _, fault := range []string{"signature", "payload", "expected-payload", "type", "digest", "PAE-digest", "SPKI", "SPKI-digest", "duplicate", "alias", "null", "trailing", "reencoded-inner"} {
		t.Run("refuse-"+fault, func(t *testing.T) {
			var frame map[string]any
			_ = json.Unmarshal(r.Envelope, &frame)
			candidate := c
			switch fault {
			case "signature":
				frame["signatures"].([]any)[0].(map[string]any)["sig"] = base64.StdEncoding.EncodeToString([]byte("not a signature"))
			case "payload":
				frame["payload"] = base64.StdEncoding.EncodeToString(append(bytes.Clone(c.Payload), ' '))
			case "expected-payload":
				candidate.Payload = append(bytes.Clone(c.Payload), ' ')
			case "type":
				frame["payloadType"] = "application/json"
			case "digest":
				candidate.PayloadDigest = "sha256:" + strings.Repeat("0", 64)
			case "PAE-digest":
				candidate.SigningInputDigest = c.PayloadDigest
			case "SPKI":
				candidate.Authority.Policy.PublicKeySPKI = []byte("foreign")
			case "SPKI-digest":
				candidate.Authority.Policy.PublicKeyDigest = "sha256:" + strings.Repeat("0", 64)
			case "alias":
				frame["Payload"] = frame["payload"]
			case "null":
				frame["payload"] = nil
			case "reencoded-inner":
				var inner any
				_ = json.Unmarshal(c.Payload, &inner)
				changed, _ := json.MarshalIndent(inner, "", " ")
				frame["payload"] = base64.StdEncoding.EncodeToString(changed)
			}
			wire, _ := json.Marshal(frame)
			if fault == "duplicate" {
				wire = append([]byte(`{"payloadType":"application/vnd.in-toto+json",`), wire[1:]...)
			}
			if fault == "trailing" {
				wire = append(wire, []byte(`{}`)...)
			}
			if v.VerifyEnvelope(context.Background(), candidate, wire) == nil {
				t.Fatal("unverified envelope accepted:", fault)
			}
		})
	}
}
