package truststatepublish_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/truststatecrypto"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	obs "pipeline-tool/internal/aprime/application/observation"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

var ctx = context.Background()
var unavailable = errors.New("fixture lost COMMIT completion")

// ledger models confirmed/uncertain transaction boundaries for application
// failure tests. Real PG triggers, locks and privileges have a separate profile.
type ledger struct {
	v                                    pub.Snapshot
	failFreeze, failAccept, failDelivery bool
	beforeAccept, beforeDelivery         func(*pub.Snapshot)
	accepts, deliveries                  int
}

func (l *ledger) FreezeTrustState(c context.Context, _ string, check func(context.Context, pub.Snapshot) ([]byte, string, error)) (pub.Snapshot, error) {
	b, d, e := check(c, l.v)
	if e != nil {
		return pub.Snapshot{}, e
	}
	l.v.Payload, l.v.PayloadDigest = bytes.Clone(b), d
	if l.failFreeze {
		l.failFreeze = false
		return pub.Snapshot{}, unavailable
	}
	return l.v, nil
}
func (l *ledger) AcceptTrustState(c context.Context, _ string, b []byte, d string, check func(context.Context, pub.Snapshot) error) (pub.Snapshot, error) {
	if l.beforeAccept != nil {
		l.beforeAccept(&l.v)
	}
	if e := check(c, l.v); e != nil {
		return pub.Snapshot{}, e
	}
	l.v.Envelope, l.v.EnvelopeDigest = bytes.Clone(b), d
	l.accepts++
	if l.failAccept {
		l.failAccept = false
		return pub.Snapshot{}, unavailable
	}
	return l.v, nil
}
func (l *ledger) DeliverTrustState(c context.Context, _ string, check func(context.Context, pub.Snapshot) error) (pub.Snapshot, error) {
	if l.beforeDelivery != nil {
		l.beforeDelivery(&l.v)
	}
	if e := check(c, l.v); e != nil {
		return pub.Snapshot{}, e
	}
	l.deliveries++
	if l.failDelivery {
		l.failDelivery = false
		return pub.Snapshot{}, unavailable
	}
	return l.v, nil
}

// signer counts signing calls while delegating to the configured trust-state signer. The
// publication tests can observe whether a repeated operation asked for a new signature.
type signer struct {
	inner pub.Signer
	calls int
}

func (s *signer) SignState(c context.Context, b []byte) ([]byte, error) {
	s.calls++
	return s.inner.SignState(c, b)
}

// sink retains the last publication, counts installation attempts and can return a
// failure. The caller's receipt can then be compared with what the destination actually
// saw.
type sink struct {
	calls int
	last  pub.Publication
	fail  bool
}

func (s *sink) Install(_ context.Context, p pub.Publication) error {
	s.calls++
	s.last = p
	if s.fail {
		return unavailable
	}
	return nil
}

// fixture uses actual Ed25519 root and delegated Witness signatures; only the
// store and sink are modeled. No returned DB label substitutes for crypto.
type fixture struct {
	p        pub.Ports
	c        pub.Config
	l        *ledger
	sign     *signer
	sink     *sink
	root     ed25519.PrivateKey
	baseline offline.KeyState
}

func newFixture(t *testing.T) *fixture {
	t.Helper()
	root := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{9}, 32))
	key := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{3}, 32))
	now := time.Date(2026, 11, 8, 12, 0, 0, 123456000, time.UTC)
	codec := truststatecrypto.Codec{}
	trust := observationcrypto.TrustDocument{Version: "aprime-witness-trust/v1", KeyID: "00000000-0000-0000-0000-000000000002", Purpose: "observation_witness", PublicKey: base64.StdEncoding.EncodeToString(key.Public().(ed25519.PublicKey)), Epoch: 1, NotBefore: now.Add(-time.Hour), NotAfter: now.Add(time.Hour)}
	b, _ := json.Marshal(trust)
	delegation, e := dsse.Sign(ctx, observationcrypto.TrustPayloadType, b, "untrusted hint", root)
	if e != nil {
		t.Fatal(e)
	}
	base := offline.KeyState{Version: offline.StateVersion, SnapshotID: "00000000-0000-0000-0000-000000000003", ControlDomainID: "domain-a", ScopeID: "00000000-0000-0000-0000-000000000004", Scope: obs.Scope{StoreID: "00000000-0000-0000-0000-000000000005", ClusterID: "cluster-a", Namespace: "ns", Deployment: "app", Container: "app", EndpointDigest: "sha256:" + strings.Repeat("a", 64), LeafSPKIDigest: "sha256:" + strings.Repeat("b", 64)}, Purpose: trust.Purpose, Epoch: 1, Revision: 3, KeyID: trust.KeyID, KeyDigest: codec.Digest(key.Public().(ed25519.PublicKey)), BundleDigest: codec.Digest(delegation), Status: "active", IssuedAt: now.Add(-time.Second), NotBefore: now.Add(-time.Second), NotAfter: now.Add(29 * time.Second)}
	b, _ = codec.EncodeState(base)
	envelope, e := dsse.Sign(ctx, offline.StatePayloadType, b, "ignored", root)
	if e != nil {
		t.Fatal(e)
	}
	a := offline.StateAnchor{SnapshotID: base.SnapshotID, ScopeID: base.ScopeID, ControlDomainID: base.ControlDomainID, Purpose: base.Purpose, EnvelopeDigest: codec.Digest(envelope), RootKeyDigest: codec.Digest(root.Public().(ed25519.PublicKey)), MinimumEpoch: 1, MinimumRevision: 3, RootNotBefore: now.Add(-2 * time.Hour), RootNotAfter: now.Add(2 * time.Hour), RootPublicKey: root.Public().(ed25519.PublicKey)}
	l := &ledger{v: pub.Snapshot{Baseline: base, RootKeyDigest: a.RootKeyDigest, Revision: 4, Epoch: 1, Status: "revoked", Source: pub.Source{Kind: "witness_key", ID: base.KeyID, Revision: 17, Actor: "security-a", ActorOID: 1234, RecordedAt: now.Add(-time.Microsecond)}, IssuedAt: now, NotAfter: now.Add(30 * time.Second), DatabaseNow: now}}
	r, e := truststatecrypto.NewSigner(root, a.RootPublicKey, a.RootKeyDigest)
	if e != nil {
		t.Fatal(e)
	}
	sign := &signer{inner: r}
	sink := &sink{}
	return &fixture{p: pub.Ports{Store: l, Codec: codec, Signer: sign, Sink: sink, States: outcomecrypto.Verifier{}, Authority: outcomecrypto.Verifier{}, Witness: observationcrypto.Verifier{}}, c: pub.Config{Anchor: a, BaselineEnvelope: envelope, Delegation: delegation}, l: l, sign: sign, sink: sink, root: root, baseline: base}
}
func (f *fixture) service(t *testing.T) *pub.Service {
	t.Helper()
	s, e := pub.New(f.p, f.c)
	if e != nil {
		t.Fatal(e)
	}
	return s
}
func refused(t *testing.T, f *fixture, why string) {
	t.Helper()
	p, e := f.service(t).Publish(ctx)
	if e == nil || len(p.Envelope) > 0 {
		t.Fatalf("publication refusal missing: %s", why)
	}
}

func TestDenyPublicationAndExactReplay(t *testing.T) {
	f := newFixture(t)
	s := f.service(t)
	a, e := s.Publish(ctx)
	if e != nil {
		t.Fatal(e)
	}
	b, e := s.Publish(ctx)
	if e != nil {
		t.Fatal(e)
	}
	if f.sign.calls != 1 || f.sink.calls != 2 || !bytes.Equal(a.Envelope, b.Envelope) || a.State.Status != "revoked" || a.Anchor.MinimumRevision != 4 || a.State.Epoch != 1 || a.State.BundleDigest != f.baseline.BundleDigest || len(a.Anchor.RootPublicKey) != 0 {
		t.Fatal("deny replay changed signature, provenance, epoch or pins")
	}
	actual, e := (outcomecrypto.Verifier{}).VerifyState(ctx, a.Envelope, func() offline.StateAnchor { x := a.Anchor; x.RootPublicKey = f.c.Anchor.RootPublicKey; return x }())
	if e != nil || actual.Status != "revoked" {
		t.Fatal("published deny signature invalid")
	}
}

func TestSourceRefusals(t *testing.T) {
	cases := map[string]func(*pub.Snapshot){
		"active": func(v *pub.Snapshot) { v.Status = "active" }, "revision": func(v *pub.Snapshot) { v.Revision = 3 }, "epoch": func(v *pub.Snapshot) { v.Epoch = 0 },
		"scope": func(v *pub.Snapshot) { v.Baseline.Scope.Namespace = "other" }, "root": func(v *pub.Snapshot) { v.RootKeyDigest = "sha256:" + strings.Repeat("0", 64) },
		"source-kind": func(v *pub.Snapshot) { v.Source.Kind = "outcome_authority" }, "source-key": func(v *pub.Snapshot) { v.Source.ID = "foreign" }, "actor": func(v *pub.Snapshot) { v.Source.ActorOID = 0 },
		"expired": func(v *pub.Snapshot) { v.DatabaseNow = v.NotAfter }, "future": func(v *pub.Snapshot) { v.DatabaseNow = v.IssuedAt.Add(-time.Nanosecond) }, "renewed": func(v *pub.Snapshot) { v.NotAfter = v.NotAfter.Add(time.Second) },
	}
	for name, mutate := range cases {
		t.Run(name, func(t *testing.T) {
			f := newFixture(t)
			mutate(&f.l.v)
			refused(t, f, name)
			if f.sign.calls != 0 || f.sink.calls != 0 {
				t.Fatal("invalid source reached signing/delivery")
			}
		})
	}
}

func TestCommitLoss(t *testing.T) {
	for _, stage := range []string{"freeze", "accept", "delivery"} {
		t.Run(stage, func(t *testing.T) {
			f := newFixture(t)
			switch stage {
			case "freeze":
				f.l.failFreeze = true
			case "accept":
				f.l.failAccept = true
			case "delivery":
				f.l.failDelivery = true
			}
			refused(t, f, stage+"-commit")
			if stage == "freeze" && f.sign.calls != 0 {
				t.Fatal("uncertain freeze reached signer")
			}
			if stage == "accept" && f.sink.calls != 0 {
				t.Fatal("uncertain acceptance reached delivery")
			}
			p, e := f.service(t).Publish(ctx)
			if e != nil || len(p.Envelope) == 0 || f.sign.calls != 1 {
				t.Fatal("COMMIT recovery resigned, renewed or failed", e)
			}
		})
	}
}

func TestSupersededAtAcceptance(t *testing.T) {
	f := newFixture(t)
	f.l.beforeAccept = func(v *pub.Snapshot) { v.Revision++; v.Source.Revision++ }
	refused(t, f, "superseded-at-acceptance")
	if f.l.accepts != 0 || f.sink.calls != 0 {
		t.Fatal("superseded snapshot accepted/delivered")
	}
}
func TestSupersededAtDelivery(t *testing.T) {
	f := newFixture(t)
	f.l.beforeDelivery = func(v *pub.Snapshot) { v.Revision++; v.Source.Revision++ }
	refused(t, f, "superseded-at-delivery")
	if f.sink.calls != 0 {
		t.Fatal("superseded snapshot delivered")
	}
}
func TestActualRootSignature(t *testing.T) {
	f := newFixture(t)
	other := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{7}, 32))
	s, e := truststatecrypto.NewSigner(other, other.Public().(ed25519.PublicKey), (truststatecrypto.Codec{}).Digest(other.Public().(ed25519.PublicKey)))
	if e != nil {
		t.Fatal(e)
	}
	f.sign.inner = s
	refused(t, f, "actual-root-signature")
	if f.l.accepts != 0 || f.sink.calls != 0 {
		t.Fatal("wrong-root snapshot reached acceptance")
	}
}
func TestHistoricalDelegationSignature(t *testing.T) {
	f := newFixture(t)
	frame, e := dsse.DecodeFrame(f.c.Delegation)
	if e != nil {
		t.Fatal(e)
	}
	other := ed25519.NewKeyFromSeed(bytes.Repeat([]byte{7}, 32))
	f.c.Delegation, e = dsse.Sign(ctx, frame.PayloadType, frame.Payload, "", other)
	if e != nil {
		t.Fatal(e)
	}
	f.baseline.BundleDigest = (truststatecrypto.Codec{}).Digest(f.c.Delegation)
	f.l.v.Baseline = f.baseline
	b, _ := json.Marshal(f.baseline)
	f.c.BaselineEnvelope, e = dsse.Sign(ctx, offline.StatePayloadType, b, "", f.root)
	if e != nil {
		t.Fatal(e)
	}
	f.c.Anchor.EnvelopeDigest = (truststatecrypto.Codec{}).Digest(f.c.BaselineEnvelope)
	refused(t, f, "delegation-signature")
	if f.sign.calls != 0 {
		t.Fatal("invalid delegation reached signer")
	}
}
func TestSinkFailureNoConfirmedPublication(t *testing.T) {
	f := newFixture(t)
	f.sink.fail = true
	refused(t, f, "sink-failure")
	if len(f.l.v.Envelope) == 0 {
		t.Fatal("acceptance was not durable before file install")
	}
}
func TestLocalSignerCannotIssueActive(t *testing.T) {
	f := newFixture(t)
	b, _ := json.Marshal(f.baseline)
	if _, e := f.sign.SignState(ctx, b); e == nil {
		t.Fatal("local signer issued active state")
	}
}

func TestSuspectedDenyPublication(t *testing.T) {
	f := newFixture(t)
	f.l.v.Status = "suspected"
	p, err := f.service(t).Publish(ctx)
	if err != nil || p.State.Status != "suspected" || p.State.Revision != 4 || p.State.Epoch != 1 {
		t.Fatal("suspected event lost its deny status or invented an epoch", err)
	}
}

func TestPublisherDetachesEnrollment(t *testing.T) {
	f := newFixture(t)
	s := f.service(t)
	f.c.Anchor.RootPublicKey[0] ^= 1
	f.c.BaselineEnvelope[0] ^= 1
	f.c.Delegation[0] ^= 1
	if _, err := s.Publish(ctx); err != nil {
		t.Fatal("caller buffers changed fixed publisher enrollment", err)
	}
}

func TestPublisherRootWindow(t *testing.T) {
	f := newFixture(t)
	f.c.Anchor.RootNotAfter = f.l.v.IssuedAt.Add(29500 * time.Millisecond)
	refused(t, f, "event-outlives-root")
	if f.sign.calls != 0 {
		t.Fatal("event beyond root validity reached signer")
	}
}

func TestRootSignerCorrespondence(t *testing.T) {
	f := newFixture(t)
	for _, fault := range []string{"key", "root", "digest"} {
		t.Run(fault, func(t *testing.T) {
			key := ed25519.PrivateKey(bytes.Clone(f.root))
			root := bytes.Clone(f.c.Anchor.RootPublicKey)
			digest := f.c.Anchor.RootKeyDigest
			switch fault {
			case "key":
				key[63] ^= 1
			case "root":
				root[0] ^= 1
			case "digest":
				digest = "sha256:" + strings.Repeat("0", 64)
			}
			if _, err := truststatecrypto.NewSigner(key, root, digest); err == nil {
				t.Fatal("root signer correspondence refusal missing:", fault)
			}
		})
	}
}

func provision(t *testing.T, p pub.Publication) (string, *truststatefile.File) {
	t.Helper()
	d := t.TempDir()
	if e := os.Chmod(d, 0700); e != nil {
		t.Fatal(e)
	}
	b, _ := json.Marshal(p)
	for n, v := range map[string][]byte{"lock": {}, "head.json": b} {
		if e := os.WriteFile(filepath.Join(d, n), v, 0600); e != nil {
			t.Fatal(e)
		}
	}
	f, e := truststatefile.Open(d)
	if e != nil {
		t.Fatal(e)
	}
	return d, f
}
func initial(f *fixture) pub.Publication {
	a := f.c.Anchor
	a.RootPublicKey = nil
	return pub.Publication{State: f.baseline, Anchor: a, Envelope: f.c.BaselineEnvelope}
}
func TestFileMonotonicRevisionAndFork(t *testing.T) {
	f := newFixture(t)
	p, e := f.service(t).Publish(ctx)
	if e != nil {
		t.Fatal(e)
	}
	d, file := provision(t, initial(f))
	if e = file.Install(ctx, p); e != nil {
		t.Fatal(e)
	}
	if e = file.Install(ctx, p); e != nil {
		t.Fatal(e)
	}
	for _, fault := range []string{"rollback", "fork", "epoch", "root", "scope"} {
		t.Run(fault, func(t *testing.T) {
			q := p
			q.Envelope = bytes.Clone(p.Envelope)
			switch fault {
			case "rollback":
				q.State.Revision--
				q.Anchor.MinimumRevision--
			case "fork":
				q.Envelope[0] ^= 1
			case "epoch":
				q.State.Revision++
				q.Anchor.MinimumRevision++
				q.State.Epoch--
				q.Anchor.MinimumEpoch--
			case "root":
				q.Anchor.RootKeyDigest = "foreign"
			case "scope":
				q.State.Scope.Namespace = "other"
			}
			if e := file.Install(ctx, q); e == nil {
				t.Fatalf("file refusal missing: %s", fault)
			}
		})
	}
	data, e := os.ReadFile(filepath.Join(d, "head.json"))
	want, _ := json.Marshal(p)
	if e != nil || !bytes.Equal(data, want) {
		t.Fatal("refused file mutation changed head")
	}
}

func TestFileWitnessRegistrationRenewal(t *testing.T) {
	original := newFixture(t)
	previous, err := original.service(t).Publish(ctx)
	if err != nil {
		t.Fatal(err)
	}
	directory, legacy := provision(t, previous)
	renewed := newFixture(t)
	renewed.c.Anchor.RootNotAfter = previous.Anchor.RootNotAfter.Add(24 * time.Hour)
	renewed.l.v.Revision++
	next, err := renewed.service(t).Publish(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if err = legacy.Install(ctx, next); !errors.Is(err, pub.ErrPublication) {
		t.Fatal("unconfigured publisher accepted registration change", err)
	}
	file, err := truststatefile.OpenWitnessPublisher(directory, renewed.c.Anchor.RootNotAfter)
	if err != nil {
		t.Fatal(err)
	}
	retained, _ := json.Marshal(previous)
	for name, change := range map[string]func(*pub.Publication){
		"unpinned deadline": func(p *pub.Publication) { p.Anchor.RootNotAfter = p.Anchor.RootNotAfter.Add(time.Hour) },
		"same revision": func(p *pub.Publication) {
			*p = previous
			p.Anchor.RootNotAfter = renewed.c.Anchor.RootNotAfter
		},
		"different root": func(p *pub.Publication) { p.Anchor.RootKeyDigest = "foreign" },
	} {
		t.Run(name, func(t *testing.T) {
			candidate := next
			change(&candidate)
			if err := file.Install(ctx, candidate); !errors.Is(err, pub.ErrPublication) {
				t.Fatal("publication was not rejected", err)
			}
			body, err := file.Read(ctx)
			if err != nil || !bytes.Equal(body, retained) {
				t.Fatal("refused extension changed the retained head", err)
			}
		})
	}
	renewed.p.Sink = file
	publisher, err := pub.NewPod(renewed.p, renewed.c)
	if err != nil {
		t.Fatal(err)
	}
	for range 2 {
		installed, err := publisher.Publish(ctx)
		if err != nil || !bytes.Equal(installed.Envelope, next.Envelope) || !installed.State.NotAfter.Equal(next.State.NotAfter) {
			t.Fatal("configured extension or exact replay failed", err)
		}
	}
	stale, err := truststatefile.OpenWitnessPublisher(directory, previous.Anchor.RootNotAfter)
	if err != nil {
		t.Fatal(err)
	}
	candidate := next
	candidate.State.Revision++
	candidate.Anchor.MinimumRevision++
	candidate.Anchor.RootNotAfter = previous.Anchor.RootNotAfter
	if err := stale.Install(ctx, candidate); !errors.Is(err, pub.ErrPublication) {
		t.Fatal("stale registration accepted a newer revision", err)
	}
	body, err := file.Read(ctx)
	want, _ := json.Marshal(next)
	if err != nil || !bytes.Equal(body, want) {
		t.Fatal("accepted registration changed after refusal", err)
	}
}

func TestFileProvisioningRefusals(t *testing.T) {
	for _, fault := range []string{"missing", "permissions", "symlink", "hardlink"} {
		t.Run(fault, func(t *testing.T) {
			f := newFixture(t)
			d, _ := provision(t, initial(f))
			head := filepath.Join(d, "head.json")
			switch fault {
			case "missing":
				if e := os.Remove(head); e != nil {
					t.Fatal(e)
				}
			case "permissions":
				if e := os.Chmod(head, 0644); e != nil {
					t.Fatal(e)
				}
			case "symlink":
				other := filepath.Join(d, "other")
				if e := os.Rename(head, other); e != nil {
					t.Fatal(e)
				}
				if e := os.Symlink(other, head); e != nil {
					t.Fatal(e)
				}
			case "hardlink":
				if e := os.Link(head, filepath.Join(d, "other")); e != nil {
					t.Fatal(e)
				}
			}
			if _, e := truststatefile.Open(d); e == nil {
				t.Fatalf("unsafe provisioning accepted: %s", fault)
			}
		})
	}
}
