package observationmatch_test

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"errors"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	recovery "pipeline-tool/internal/aprime/application/floorrecovery"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/floorrecovery"
	public "pipeline-tool/internal/aprime/bootstrap/outcomecurrent"
)

// recoveryCodec adds plan serialization to the real checkpoint codec for recovery tests.
// This keeps head encoding compatible with the consumer while the test constructs and
// checks recovery plans.
type recoveryCodec struct{ trustcheckpointfile.Codec }

func (recoveryCodec) EncodePlan(p recovery.Plan) ([]byte, error) { return json.Marshal(p) }

// recoveryInstaller models only SQL response timing; signature verification and
// retained heads are actual. SQL/ACL/locks/COMMIT are tested in the live profile.
type recoveryInstaller struct {
	calls                int
	lost, stale, foreign bool
	saved                recovery.Receipt
	after                func()
}

func (m *recoveryInstaller) Install(_ context.Context, b []byte) (recovery.Receipt, error) {
	m.calls++
	var p recovery.Plan
	if err := json.Unmarshal(b, &p); err != nil {
		return recovery.Receipt{}, err
	}
	m.saved = recovery.Receipt{ServiceID: p.ServiceID, PreviousIncarnationID: p.PreviousIncarnationID, IncarnationID: p.NextIncarnationID, PlanDigest: (recoveryCodec{}).Digest(b), EnrollmentCount: int64(len(p.Entries))}
	if m.after != nil {
		m.after()
	}
	if m.lost {
		return recovery.Receipt{}, errors.New("modeled lost cutover COMMIT")
	}
	r := m.saved
	if m.stale {
		r.PlanDigest = "sha256:" + string(bytes.Repeat([]byte{'f'}, 64))
	}
	if m.foreign {
		r.IncarnationID = p.PreviousIncarnationID
	}
	return r, nil
}
func (m *recoveryInstaller) Confirm(context.Context, []byte) (recovery.Receipt, error) {
	m.calls++
	return m.saved, nil
}
func recoveryFixture(t *testing.T) (*checkpointFixture, recovery.Anchor, []fence.Record) {
	t.Helper()
	f := newCheckpointFixture(t)
	if _, err := f.service(t).Adopt(context.Background(), current.Witness, f.bundle(t, 1, 4, 1, "revoked", nil, nil)); err != nil {
		t.Fatal(err)
	}
	h := f.head(t)
	d, err := (recoveryCodec{}).HeadDigest(h)
	if err != nil {
		t.Fatal(err)
	}
	floor := current.Floor{CheckpointID: h.CheckpointID, EnrollmentID: h.EnrollmentID, Sequence: h.Sequence, Digest: d}
	f.c.Floor = floor
	a := recovery.Anchor{ServiceID: "00000000-0000-0000-0000-00000000fd01", PreviousIncarnationID: "00000000-0000-0000-0000-00000000fd02", NextIncarnationID: "00000000-0000-0000-0000-00000000fd03", Targets: []recovery.Target{{Floor: floor, Writer: "fresh_writer", Recovery: "fresh_reader", Verify: f.service(t)}}}
	return f, a, []fence.Record{{ServiceID: a.ServiceID, IncarnationID: a.PreviousIncarnationID, Floor: floor, Head: h}}
}
func TestReincarnationRetainsActualExpiredDeny(t *testing.T) {
	f, a, records := recoveryFixture(t)
	f.clock.now = f.clock.now.Add(31 * time.Second)
	p, err := recovery.Prepare(context.Background(), a, records, recoveryCodec{})
	if err != nil || len(p.Entries) != 1 {
		t.Fatal(err)
	}
	b, err := (recoveryCodec{}).EncodeHead(records[0].Head)
	if err != nil || !bytes.Equal(p.Entries[0].Body, b) {
		t.Fatal("recovery changed signed/checkpoint bytes", err)
	}
	m := &recoveryInstaller{}
	r, err := recovery.Apply(context.Background(), a, records, recoveryCodec{}, m, false)
	if err != nil || r != m.saved || m.calls != 1 {
		t.Fatal("confirmed exact cutover missing", err)
	}
	records[0].Head.WitnessEnvelope[0] ^= 1
	if !bytes.Equal(p.Entries[0].Body, b) {
		t.Fatal("prepared bytes alias candidate")
	}
}
func TestReincarnationInputRefusals(t *testing.T) {
	for _, fault := range []string{"service", "incarnation", "stale-floor", "future-floor", "future-head", "fork", "missing", "duplicate", "extra", "target-duplicate", "reuse-incarnation", "same-login", "clock-rollback"} {
		t.Run(fault, func(t *testing.T) {
			f, a, r := recoveryFixture(t)
			switch fault {
			case "service":
				r[0].ServiceID = a.NextIncarnationID
			case "incarnation":
				r[0].IncarnationID = a.NextIncarnationID
			case "stale-floor":
				r[0].Floor.Sequence--
			case "future-floor":
				r[0].Floor.Sequence++
			case "future-head":
				r[0].Head.Sequence++
				r[0].Floor.Sequence = r[0].Head.Sequence
				d, err := (recoveryCodec{}).HeadDigest(r[0].Head)
				if err != nil {
					t.Fatal(err)
				}
				r[0].Floor.Digest = d
			case "fork":
				r[0].Head.CheckedAt = r[0].Head.CheckedAt.Add(-time.Nanosecond)
			case "missing":
				r = nil
			case "duplicate":
				r = append(r, r[0])
				a.Targets = append(a.Targets, a.Targets[0])
			case "extra":
				r = append(r, r[0])
			case "target-duplicate":
				a.Targets = append(a.Targets, a.Targets[0])
				r = append(r, r[0])
				r[1].Floor.CheckpointID = a.NextIncarnationID
			case "reuse-incarnation":
				a.NextIncarnationID = a.PreviousIncarnationID
			case "same-login":
				a.Targets[0].Recovery = a.Targets[0].Writer
			case "clock-rollback":
				f.clock.now = f.clock.now.Add(-time.Nanosecond)
			}
			m := &recoveryInstaller{}
			if receipt, err := recovery.Apply(context.Background(), a, r, recoveryCodec{}, m, false); err == nil || receipt.IncarnationID != "" {
				t.Fatalf("recovery input refusal missing: %s", fault)
			}
			if m.calls != 0 {
				t.Fatal("unverified input reached restore installer")
			}
		})
	}
}
func TestReincarnationActualRoot(t *testing.T) {
	f, a, r := recoveryFixture(t)
	bad := f.bundle(t, 1, 4, 1, "revoked", nil, ed25519.NewKeyFromSeed(bytes.Repeat([]byte{97}, 32)))
	raw, err := (recoveryCodec{}).PublicationEnvelope(bad)
	if err != nil {
		t.Fatal(err)
	}
	r[0].Head.WitnessEnvelope = raw
	d, err := (recoveryCodec{}).HeadDigest(r[0].Head)
	if err != nil {
		t.Fatal(err)
	}
	r[0].Floor.Digest = d
	a.Targets[0].Floor = r[0].Floor
	f.c.Floor = r[0].Floor
	a.Targets[0].Verify = f.service(t)
	if _, err := recovery.Prepare(context.Background(), a, r, recoveryCodec{}); err == nil {
		t.Fatal("restore labels replaced actual root signature")
	}
}
func TestReincarnationUnconfirmedReceipt(t *testing.T) {
	for _, fault := range []string{"lost", "stale", "foreign"} {
		t.Run(fault, func(t *testing.T) {
			_, a, r := recoveryFixture(t)
			m := &recoveryInstaller{lost: fault == "lost", stale: fault == "stale", foreign: fault == "foreign"}
			if got, err := recovery.Apply(context.Background(), a, r, recoveryCodec{}, m, false); err == nil || got.IncarnationID != "" {
				t.Fatalf("unconfirmed cutover receipt accepted: %s", fault)
			}
			if m.calls != 1 {
				t.Fatal("uncertain cutover retried")
			}
			if got, err := recovery.Apply(context.Background(), a, r, recoveryCodec{}, m, true); err != nil || got != m.saved || m.calls != 2 {
				t.Fatal("exact explicit confirm failed", err)
			}
		})
	}
}

func TestReincarnationPostInstallCancellation(t *testing.T) {
	_, a, r := recoveryFixture(t)
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	m := &recoveryInstaller{after: cancel}
	if got, err := recovery.Apply(ctx, a, r, recoveryCodec{}, m, false); err == nil || got.IncarnationID != "" {
		t.Fatal("cutover returned receipt after cancellation")
	}
	if m.calls != 1 || m.saved.IncarnationID == "" {
		t.Fatal("modeled cutover was not committed before cancellation")
	}
}
func TestReincarnationCompleteSortedSet(t *testing.T) {
	_, a, r := recoveryFixture(t)
	f2, other, second := recoveryFixture(t)
	second[0].Head.CheckpointID = "00000000-0000-0000-0000-00000000fd04"
	second[0].Head.EnrollmentID = "00000000-0000-0000-0000-00000000fd05"
	second[0].Floor.CheckpointID = second[0].Head.CheckpointID
	second[0].Floor.EnrollmentID = second[0].Head.EnrollmentID
	d, err := (recoveryCodec{}).HeadDigest(second[0].Head)
	if err != nil {
		t.Fatal(err)
	}
	second[0].Floor.Digest = d
	f2.c.Floor = second[0].Floor
	other.Targets[0].Floor = second[0].Floor
	other.Targets[0].Verify = f2.service(t)
	a.Targets = append([]recovery.Target{other.Targets[0]}, a.Targets...)
	r = append(r, second...)
	p, err := recovery.Prepare(context.Background(), a, r, recoveryCodec{})
	if err != nil || len(p.Entries) != 2 {
		t.Fatal(err)
	}
	if p.Entries[0].Floor.CheckpointID > p.Entries[1].Floor.CheckpointID {
		t.Fatal("plan order depends on input order")
	}
	if _, err := recovery.Prepare(context.Background(), a, r[:1], recoveryCodec{}); err == nil {
		t.Fatal("partial recovery roster accepted")
	}
}

// Bootstrap preparation must cross real strict DTO/public-key/file wiring. The
// original signed fixture is reissued at process time so this regression does
// not depend on a fixed test date; it grants no outcome or CI clearance.
func TestReincarnationBootstrapPrepareRetained(t *testing.T) {
	f, a, r := recoveryFixture(t)
	f.clock.now = time.Now().UTC().Add(-time.Second)
	for i := range f.x.state {
		v := &f.x.state[i]
		v.IssuedAt = f.clock.now.Add(-time.Millisecond)
		v.NotBefore = v.IssuedAt
		v.NotAfter = v.IssuedAt.Add(30 * time.Second)
		anchor := &f.x.config.OutcomeState
		if i == 1 {
			anchor = &f.x.config.WitnessState
		}
		anchor.RootNotBefore = v.NotBefore.Add(-time.Hour)
		anchor.RootNotAfter = v.NotAfter.Add(time.Hour)
		f.x.sealState(t, i)
	}
	f.c.Trust.OutcomeState = f.x.config.OutcomeState
	f.c.Trust.WitnessState = f.x.config.WitnessState
	f.c.Trust.OutcomeStateEnvelope = f.x.config.OutcomeStateEnvelope
	f.c.Trust.WitnessStateEnvelope = f.x.config.WitnessStateEnvelope
	r[0].Head.CheckedAt = f.clock.now
	r[0].Head.OutcomeEnvelope = bytes.Clone(f.c.Trust.OutcomeStateEnvelope)
	deny, err := (recoveryCodec{}).PublicationEnvelope(f.bundle(t, 1, 4, 1, "revoked", nil, nil))
	if err != nil {
		t.Fatal(err)
	}
	r[0].Head.WitnessEnvelope = deny
	d, err := (recoveryCodec{}).HeadDigest(r[0].Head)
	if err != nil {
		t.Fatal(err)
	}
	r[0].Floor.Digest = d
	f.c.Floor = r[0].Floor
	dir := t.TempDir()
	write := func(name string, b []byte) string {
		t.Helper()
		p := filepath.Join(dir, name)
		if err := os.WriteFile(p, b, 0600); err != nil {
			t.Fatal(err)
		}
		return p
	}
	root := func(i int) string {
		t.Helper()
		b, err := x509.MarshalPKIXPublicKey(f.x.root[i].Public())
		if err != nil {
			t.Fatal(err)
		}
		return write([]string{"outcome.pem", "witness.pem"}[i], pem.EncodeToMemory(&pem.Block{Type: "PUBLIC KEY", Bytes: b}))
	}
	c := public.Config{Floor: r[0].Floor, Scope: f.c.Trust.Scope, MaxSnapshotAgeMilliseconds: f.c.Trust.MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds: f.c.Trust.MaxEvidenceAgeMilliseconds}
	c.Outcome.RootPublicKey = root(0)
	c.Outcome.Authority = f.c.Trust.Authority
	c.Outcome.State = f.c.Trust.OutcomeState
	c.Outcome.AuthorityFile = write("authority.json", f.c.Trust.AuthorityEnvelope)
	c.Outcome.BaselineFile = write("outcome-state.json", f.c.Trust.OutcomeStateEnvelope)
	c.Witness.RootPublicKey = root(1)
	c.Witness.State = f.c.Trust.WitnessState
	c.Witness.TrustDigest = f.c.Trust.WitnessBundleDigest
	c.Witness.TrustFile = write("trust.json", f.c.Trust.WitnessBundle)
	c.Witness.BaselineFile = write("witness-state.json", f.c.Trust.WitnessStateEnvelope)
	config := bootstrap.Config{ServiceID: a.ServiceID, PreviousIncarnationID: a.PreviousIncarnationID, NextIncarnationID: a.NextIncarnationID, Enrollments: []bootstrap.Enrollment{{Consumer: c, Writer: a.Targets[0].Writer, Recovery: a.Targets[0].Recovery}}}
	b, err := json.Marshal(config)
	if err != nil {
		t.Fatal(err)
	}
	path := write("config.json", b)
	b, err = json.Marshal(struct {
		Version string
		Records []fence.Record
	}{"aprime-floor-retained/v1", r})
	if err != nil {
		t.Fatal(err)
	}
	candidate := write("retained.json", b)
	var out bytes.Buffer
	if err := bootstrap.Run(context.Background(), "prepare", path, candidate, &out); err != nil {
		t.Fatal("actual bootstrap recovery preparation rejected strict records frame", err)
	}
	var prepared struct {
		PlanDigest string
		Plan       recovery.Plan
	}
	if err := json.Unmarshal(out.Bytes(), &prepared); err != nil || len(prepared.Plan.Entries) != 1 {
		t.Fatal("public recovery plan missing", err)
	}
	canonical, err := (recoveryCodec{}).EncodePlan(prepared.Plan)
	if err != nil || prepared.PlanDigest != (recoveryCodec{}).Digest(canonical) {
		t.Fatal("bootstrap plan digest mismatch", err)
	}
	for _, bad := range []string{`[]`, `{"Version":"foreign","Records":[]}`, `{"Version":"aprime-floor-retained/v1","Version":"aprime-floor-retained/v1","Records":[]}`, `{"Version":"aprime-floor-retained/v1","Records":null}`} {
		if err := os.WriteFile(candidate, []byte(bad), 0600); err != nil {
			t.Fatal(err)
		}
		out.Reset()
		if err := bootstrap.Run(context.Background(), "prepare", path, candidate, &out); err == nil || out.Len() != 0 {
			t.Fatal("ambiguous retained frame accepted")
		}
	}
}
