package podobservation_test

import (
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"math/big"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
	"pipeline-tool/internal/aprime/plan"
	"slices"
	"testing"
	"time"
)

// podSignLedger is an explicit memory oracle. It proves no PostgreSQL lock,
// durable marker or actual provider property; the separate live runner does.
type podSignLedger struct {
	proof                   *podOutcomeLedger
	expected                signing.PodExpected
	frozen                  freeze.FrozenPayload
	envelope                []byte
	rounds, limit, accepted int64
	seen                    map[string]bool
	before                  func()
	loss                    string
}

func (l *podSignLedger) snapshot() signing.PodSnapshot {
	live, _ := l.proof.LoadPodOutcome(context.Background(), "", "")
	return signing.PodSnapshot{Context: live, Frozen: l.frozen, Envelope: l.envelope, RoundsUsed: l.rounds, RoundsLimit: l.limit}
}
func (l *podSignLedger) BeginPodOutcomeSigning(ctx context.Context, e signing.PodExpected, _ string, check func(context.Context, signing.PodSnapshot) error) (signing.Start, error) {
	if err := check(ctx, l.snapshot()); err != nil {
		return signing.Start{}, err
	}
	if len(l.envelope) > 0 {
		return signing.Start{CommandID: e.CommandID, Envelope: l.envelope}, nil
	}
	if l.seen[e.CommandID] || l.rounds >= l.limit {
		return signing.Start{}, signing.ErrSigning
	}
	l.seen[e.CommandID] = true
	l.rounds++
	if l.loss == "marker" {
		return signing.Start{}, signing.ErrSigning
	}
	return signing.Start{New: true, CommandID: e.CommandID}, nil
}
func (l *podSignLedger) CompletePodOutcomeSigning(ctx context.Context, e signing.PodExpected, _ string, run func(context.Context, signing.PodSnapshot, func(context.Context) (signing.PodSnapshot, error)) ([]byte, error)) (signing.Result, error) {
	if l.before != nil {
		l.before()
	}
	if len(l.envelope) == 0 && !l.seen[e.CommandID] {
		return signing.Result{}, signing.ErrSigning
	}
	frame, err := run(ctx, l.snapshot(), func(context.Context) (signing.PodSnapshot, error) { return l.snapshot(), nil })
	if err != nil {
		return signing.Result{}, err
	}
	replay := len(l.envelope) > 0
	if !replay {
		l.envelope = slices.Clone(frame)
		l.accepted++
	}
	if l.loss == "accept" {
		return signing.Result{}, signing.ErrSigning
	}
	return signing.Result{CommandID: l.expected.CommandID, AttemptID: e.Outcome.Pod.Work.AttemptID, PayloadDigest: l.frozen.PayloadDigest, EnvelopeDigest: outcomecrypto.Digest(l.envelope), Envelope: slices.Clone(l.envelope), StoredAt: l.proof.f.clock.now, Replayed: replay}, nil
}

// podKMS performs real P-256 math locally under a one-claim token for unit
// semantics only. Actual TLS/SPKI/provider/ACL/IO evidence belongs to live tests.
type podKMS struct {
	ref             string
	contacts, signs int
	hook            func(int)
	after           func()
	fail            string
}

func (k *podKMS) KeyRef() string { return k.ref }
func (k *podKMS) Sign(ctx context.Context, command signing.AuthorizedSigning) ([]byte, error) {
	wire, recheck, err := command.Claim()
	if err != nil {
		return nil, err
	}
	if _, _, err = command.Claim(); err == nil {
		return nil, signing.ErrSigning
	}
	for n := 1; n <= 2; n++ {
		if k.hook != nil {
			k.hook(n)
		}
		if err = recheck(ctx); err != nil {
			return nil, err
		}
		k.contacts++
	}
	hash, err := hex.DecodeString(wire.SigningInputDigest[7:])
	if err != nil {
		return nil, err
	}
	x, y := elliptic.P256().ScalarBaseMult([]byte{33})
	key := &ecdsa.PrivateKey{PublicKey: ecdsa.PublicKey{Curve: elliptic.P256(), X: x, Y: y}, D: big.NewInt(33)}
	if k.fail == "key" {
		key.D = big.NewInt(34)
		key.X, key.Y = elliptic.P256().ScalarBaseMult(key.D.Bytes())
	}
	signature, err := ecdsa.SignASN1(rand.Reader, key, hash)
	if err != nil {
		return nil, err
	}
	k.signs++
	if k.after != nil {
		k.after()
	}
	if k.fail == "lost" {
		return nil, signing.ErrSigning
	}
	return signature, nil
}
func podSignFixture(t *testing.T, profiles ...plan.TransportProfile) (*fixture, *podSignLedger, *podKMS, *signing.PodService, signing.PodExpected) {
	t.Helper()
	f, proof, checks, e, anchor, _, policy := podOutcomeFixture(t, profiles...)
	p, err := checks.Prepare(context.Background(), e)
	if err != nil {
		t.Fatal(err)
	}
	receipt, err := checks.Freeze(context.Background(), p)
	if err != nil {
		t.Fatal(err)
	}
	e.CommandID = "aabb0000-1111-1111-1111-111111111111"
	l := &podSignLedger{proof: proof, expected: e, frozen: freeze.FrozenPayload{Receipt: receipt, PayloadType: freeze.PayloadType, Payload: slices.Clone(p.Details().Payload)}, limit: 3, seen: map[string]bool{}}
	k := &podKMS{ref: policy.KeyRef}
	s, err := signing.NewPod(l, checks, outcomecrypto.PodVerifier{}, k, anchor.AuthorityID)
	if err != nil {
		t.Fatal(err)
	}
	return f, l, k, s, e
}

func TestPodSigningExactEnvelopeAndNoContactReplay(t *testing.T) {
	_, l, k, s, e := podSignFixture(t)
	r, err := s.Sign(context.Background(), e)
	if err != nil || l.accepted != 1 || l.rounds != 1 || k.contacts != 2 || k.signs != 1 || r.Replayed {
		t.Fatal("v2 real-math signing failed", r, err)
	}
	var frame struct {
		Payload string `json:"payload"`
	}
	if json.Unmarshal(r.Envelope, &frame) != nil {
		t.Fatal("envelope")
	}
	raw, _ := base64.StdEncoding.DecodeString(frame.Payload)
	if string(raw) != string(l.frozen.Payload) || r.PayloadDigest != l.frozen.PayloadDigest {
		t.Fatal("signed a regenerated or foreign payload")
	}
	r2, err := s.Sign(context.Background(), e)
	if err != nil || !r2.Replayed || string(r2.Envelope) != string(r.Envelope) || k.contacts != 2 || l.accepted != 1 || l.rounds != 1 {
		t.Fatal("saved replay contacted KMS or changed bytes", err)
	}
}
func TestPodSigningNoUnconfirmedMarkerOrAcceptance(t *testing.T) {
	for _, loss := range []string{"marker", "accept"} {
		t.Run(loss, func(t *testing.T) {
			_, l, k, s, e := podSignFixture(t)
			l.loss = loss
			r, err := s.Sign(context.Background(), e)
			if err == nil || len(r.Envelope) > 0 || l.rounds != 1 || (loss == "marker" && k.contacts != 0) || (loss == "accept" && (k.contacts != 2 || l.accepted != 1)) {
				t.Fatal("unconfirmed signing commit returned envelope or grant", loss, r, err)
			}
			l.loss = ""
			_, err = s.Sign(context.Background(), e)
			if loss == "marker" && (err == nil || k.contacts != 0) {
				t.Fatal("uncertain marker reused")
			}
			if loss == "accept" && (err != nil || k.contacts != 2 || l.rounds != 1) {
				t.Fatal("uncertain acceptance repeated KMS")
			}
		})
	}
}
func TestPodSigningRefusalsBeforeMarker(t *testing.T) {
	for _, fault := range []string{"CI", "payload-poison", "head", "key-ref", "epoch", "signature"} {
		t.Run(fault, func(t *testing.T) {
			f, l, k, s, e := podSignFixture(t)
			switch fault {
			case "CI":
				e.Outcome.Context.Intent.Principal = "foreign"
			case "payload-poison":
				l.frozen.Payload = append(l.frozen.Payload, ' ')
				l.frozen.PayloadDigest = outcomecrypto.Digest(l.frozen.Payload)
			case "head":
				f.authority.denied = true
			case "key-ref":
				k.ref = "openbao-transit://foreign/key/versions/1"
			case "epoch":
				l.proof.snapshot.Registry.Epoch++
			case "signature":
				f.store.signed.Envelope[len(f.store.signed.Envelope)-7] ^= 1
			}
			r, err := s.Sign(context.Background(), e)
			if err == nil || len(r.Envelope) > 0 || l.rounds != 0 || k.contacts != 0 {
				t.Fatal("unsafe v2 signing reached marker or KMS:", fault)
			}
		})
	}
}
func TestPodSigningLockedAndTLSRechecks(t *testing.T) {
	for _, stage := range []string{"locked", "TLS-1", "TLS-2", "after-Sign"} {
		t.Run(stage, func(t *testing.T) {
			f, l, k, s, e := podSignFixture(t)
			deny := func() { f.authority.denied = true }
			switch stage {
			case "locked":
				l.before = deny
			case "TLS-1":
				k.hook = func(n int) {
					if n == 1 {
						deny()
					}
				}
			case "TLS-2":
				k.hook = func(n int) {
					if n == 2 {
						deny()
					}
				}
			case "after-Sign":
				k.after = func() { f.clock.now = f.clock.now.Add(61 * time.Second); f.store.info.DatabaseNow = f.clock.now }
			}
			r, err := s.Sign(context.Background(), e)
			want := map[string]int{"locked": 0, "TLS-1": 0, "TLS-2": 1, "after-Sign": 2}[stage]
			if err == nil || len(r.Envelope) > 0 || l.rounds != 1 || l.accepted != 0 || k.contacts != want {
				t.Fatal("stale v2 signing used or accepted:", stage, k.contacts)
			}
		})
	}
}
func TestPodSigningActualReturnedAndSavedECDSA(t *testing.T) {
	for _, fault := range []string{"returned-key", "saved-signature", "saved-payload"} {
		t.Run(fault, func(t *testing.T) {
			_, l, k, s, e := podSignFixture(t)
			if fault == "returned-key" {
				k.fail = "key"
				if r, err := s.Sign(context.Background(), e); err == nil || len(r.Envelope) > 0 || l.accepted != 0 {
					t.Fatal("foreign actual KMS signature accepted")
				}
				return
			}
			if _, err := s.Sign(context.Background(), e); err != nil {
				t.Fatal(err)
			}
			var frame map[string]json.RawMessage
			json.Unmarshal(l.envelope, &frame)
			if fault == "saved-signature" {
				var sigs []map[string]string
				json.Unmarshal(frame["signatures"], &sigs)
				sig, _ := base64.StdEncoding.DecodeString(sigs[0]["sig"])
				sig[len(sig)-1] ^= 1
				sigs[0]["sig"] = base64.StdEncoding.EncodeToString(sig)
				frame["signatures"], _ = json.Marshal(sigs)
			} else {
				frame["payload"], _ = json.Marshal(base64.StdEncoding.EncodeToString(append(slices.Clone(l.frozen.Payload), ' ')))
			}
			l.envelope, _ = json.Marshal(frame)
			if r, err := s.Sign(context.Background(), e); err == nil || len(r.Envelope) > 0 || k.contacts != 2 || l.rounds != 1 {
				t.Fatal("poisoned accepted v2 envelope trusted:", fault)
			}
		})
	}
}
func TestPodSigningExplicitRetryKeepsFrozenPAEAndBudget(t *testing.T) {
	_, l, k, s, e := podSignFixture(t)
	k.fail = "lost"
	original := slices.Clone(l.frozen.Payload)
	if _, err := s.Sign(context.Background(), e); err == nil {
		t.Fatal("lost provider reply returned success")
	}
	if _, err := s.Sign(context.Background(), e); err == nil || k.contacts != 2 {
		t.Fatal("same marker repeated provider IO")
	}
	k.fail = ""
	e.CommandID = "aabb0000-2222-1111-1111-111111111111"
	if _, err := s.Sign(context.Background(), e); err != nil || k.contacts != 4 || l.rounds != 2 || string(l.frozen.Payload) != string(original) {
		t.Fatal("explicit retry changed bytes or bypassed accounting", err)
	}
}
