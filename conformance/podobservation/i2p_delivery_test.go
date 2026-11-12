//go:build linux

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	"pipeline-tool/internal/aprime/adapters/truststatecrypto"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	"pipeline-tool/internal/aprime/application/deliverydispatch"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	pubjob "pipeline-tool/internal/aprime/application/truststatejob"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
	"pipeline-tool/internal/aprime/plan"
)

const deliveryToken = "9a000000-1111-1111-1111-111111111111"

// i2pPublicationLedger models the OperationStore event, publication and
// worker report. Signing, the file sink and application checks are real.
type i2pPublicationLedger struct {
	snapshot pub.Snapshot
	status   pubjob.Status
}

func (l *i2pPublicationLedger) FreezeTrustState(ctx context.Context, _ string, check func(context.Context, pub.Snapshot) ([]byte, string, error)) (pub.Snapshot, error) {
	payload, digest, err := check(ctx, l.snapshot)
	if err != nil {
		return pub.Snapshot{}, err
	}
	l.snapshot.Payload, l.snapshot.PayloadDigest = payload, digest
	return l.snapshot, nil
}

func (l *i2pPublicationLedger) AcceptTrustState(ctx context.Context, _ string, envelope []byte, digest string, check func(context.Context, pub.Snapshot) error) (pub.Snapshot, error) {
	if err := check(ctx, l.snapshot); err != nil {
		return pub.Snapshot{}, err
	}
	l.snapshot.Envelope, l.snapshot.EnvelopeDigest = bytes.Clone(envelope), digest
	return l.snapshot, nil
}

func (l *i2pPublicationLedger) DeliverTrustState(ctx context.Context, _ string, check func(context.Context, pub.Snapshot) error) (pub.Snapshot, error) {
	return l.snapshot, check(ctx, l.snapshot)
}

func (l *i2pPublicationLedger) Claim(_ context.Context, snapshotID string, revision int64) (pubjob.Claim, error) {
	s := &l.status
	if s.State != "queued" || s.Event.SnapshotID != snapshotID || s.Event.Revision != revision {
		return pubjob.Claim{}, pubjob.ErrJob
	}
	s.State, s.Worker, s.WorkerOID, s.ClaimedAt = "claimed", "publisher", 1, l.snapshot.DatabaseNow
	return pubjob.Claim{Job: *s, Token: deliveryToken}, nil
}

func (l *i2pPublicationLedger) Report(_ context.Context, snapshotID string, revision int64, token, digest string) (pubjob.Status, error) {
	s := &l.status
	if s.State != "claimed" || token != deliveryToken || s.Event.SnapshotID != snapshotID || s.Event.Revision != revision || digest != l.snapshot.EnvelopeDigest {
		return pubjob.Status{}, pubjob.ErrJob
	}
	s.State, s.EnvelopeDigest, s.ReportedAt = "completed", digest, l.snapshot.DatabaseNow
	return *s, nil
}

func (l *i2pPublicationLedger) Confirmed(context.Context) (current.DeliveryPin, bool, error) {
	s := l.status
	if s.State != "completed" || s.EnvelopeDigest != l.snapshot.EnvelopeDigest {
		return current.DeliveryPin{}, false, nil
	}
	return current.DeliveryPin{Purpose: l.snapshot.Baseline.Purpose, SnapshotID: s.Event.SnapshotID,
		Status: s.Event.Status, Revision: s.Event.Revision, Epoch: s.Event.Epoch, EnvelopeDigest: s.EnvelopeDigest,
		IssuedAt: s.Event.IssuedAt, NotAfter: s.Event.NotAfter}, true, nil
}

type i2pEventPublisher struct{ *pub.Service }

func (p i2pEventPublisher) Publish(ctx context.Context, event pub.Event) (pub.Publication, error) {
	return p.PublishEvent(ctx, event)
}

// i2pDeliveryLedger models the distinct floor queue and exact CAS. It provides
// no crypto authority. The real fence wraps the real local checkpoint file.
type i2pDeliveryLedger struct {
	now      time.Time
	status   job.Status
	floor    fence.Record
	advances int
}

func (l *i2pDeliveryLedger) Now() time.Time                             { return l.now }
func (*i2pDeliveryLedger) Wait(context.Context, time.Duration) error    { return cycle.ErrCycle }
func (*i2pDeliveryLedger) Record(context.Context, cycle.Event) error    { return nil }
func (l *i2pDeliveryLedger) Read(context.Context) (fence.Record, error) { return l.floor, nil }

func (l *i2pDeliveryLedger) Advance(_ context.Context, prior current.Floor, next current.Head) (fence.Record, error) {
	if prior != l.floor.Floor || next.Sequence != prior.Sequence+1 {
		return fence.Record{}, fence.ErrFence
	}
	digest, err := (trustcheckpointfile.Codec{}).HeadDigest(next)
	if err != nil {
		return fence.Record{}, err
	}
	l.advances++
	l.floor.Head, l.floor.Floor.Sequence, l.floor.Floor.Digest = next, next.Sequence, digest
	return l.floor, nil
}

func (l *i2pDeliveryLedger) Enqueue(_ context.Context, pin current.DeliveryPin) (deliverydispatch.EnqueueResult, error) {
	l.status.Pin, l.status.State, l.status.EnqueuedAt = pin, "queued", l.now
	return deliverydispatch.EnqueueResult{Scope: l.status.Scope, Pin: pin, EnqueuedAt: l.now}, nil
}

func (l *i2pDeliveryLedger) ReadLatest(context.Context) (job.Status, bool, error) {
	return l.status, l.status.State != "", nil
}

func (l *i2pDeliveryLedger) Claim(_ context.Context, revision int64) (job.Claim, error) {
	s := &l.status
	if s.State != "queued" || s.Pin.Revision != revision {
		return job.Claim{}, job.ErrJob
	}
	s.State, s.Worker, s.WorkerOID = "claimed", "consumer", 2
	s.ClaimedAt, s.PreviousSequence = l.now, l.floor.Floor.Sequence
	return job.Claim{Job: *s, Token: deliveryToken}, nil
}

func (l *i2pDeliveryLedger) Report(_ context.Context, revision int64, token string, result job.Result) (job.Status, error) {
	s := &l.status
	if s.State != "claimed" || revision != s.Pin.Revision || token != deliveryToken {
		return job.Status{}, job.ErrJob
	}
	s.State, s.ReportedAt, s.Result = "completed", l.now, result
	if result == (job.Result{}) {
		s.State = "attention_required"
	}
	return *s, nil
}

// i2pDeliveryFollower runs bounded acquisition and real pinned adoption with
// the local queue/floor models. The generated-config cases use the runtime
// I2P client as the acquisition source.
type i2pDeliveryFollower struct {
	env       cycle.Environment
	policy    cycle.Policy
	read      func(context.Context) ([]byte, error)
	consumer  *current.PodService
	pin       current.DeliveryPin
	adoptions int
}

func (f *i2pDeliveryFollower) Deliver(ctx context.Context, pin current.DeliveryPin) (current.Receipt, error) {
	f.pin = pin
	r, err := cycle.Follow(ctx, f.env, f.policy, f, f, pin.Purpose)
	return r.Receipt, err
}

func (f *i2pDeliveryFollower) Fetch(ctx context.Context, budget time.Duration) ([]byte, error) {
	ctx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	return f.read(ctx)
}

func (f *i2pDeliveryFollower) Adopt(ctx context.Context, _ string, body []byte, budget time.Duration) (current.Receipt, error) {
	ctx, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	f.adoptions++
	return f.consumer.AdoptDelivery(ctx, f.pin, body)
}

func provisionDeliveryHead(t *testing.T, head any) string {
	t.Helper()
	dir := t.TempDir()
	if err := os.Chmod(dir, 0700); err != nil {
		t.Fatal(err)
	}
	data, err := json.Marshal(head)
	if err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(dir, "head.json"), data, 0600); err != nil {
		t.Fatal(err)
	}
	if err = os.WriteFile(filepath.Join(dir, "lock"), nil, 0600); err != nil {
		t.Fatal(err)
	}
	return dir
}

func TestI2POutcomePublicationRelayAndRunNext(t *testing.T) {
	modes := []string{"exact", "foreign route", "expired publication"}
	fixture := os.Getenv("APRIME_I2P_PREFLIGHT_FIXTURE")
	if fixture != "" {
		modes = append(modes, generatedPair, generatedForeignRoute, generatedSAMRefused,
			generatedWrongServerPin, generatedWrongReaderPin, generatedWrongDestination, generatedReboundDestination,
			generatedWrongSAMAddress, generatedWrongCAFile, generatedWrongReaderCert, generatedWrongServerName, generatedWrongRouteDigest,
			generatedWrongCADigest, generatedWrongCredentialDigest, generatedWrongReaderKey, generatedExpiredReaderCert,
			generatedExpiredFeedCert, generatedExpiredFeedCA, generatedExpiredReaderCA, generatedReaderBeforeValidity,
			generatedFeedBeforeValidity, generatedFeedCABeforeValidity, generatedReaderCABeforeValidity, generatedWrongReaderEKU,
			generatedWrongFeedEKU)
	}
	for _, mode := range modes {
		t.Run(mode, func(t *testing.T) {
			ctx := context.Background()
			foreignRoute := mode == "foreign route" || mode == generatedForeignRoute
			transportRefused := mode == generatedSAMRefused || mode == generatedWrongServerPin || mode == generatedWrongReaderPin ||
				mode == generatedWrongDestination || mode == generatedReboundDestination || mode == generatedWrongSAMAddress ||
				mode == generatedWrongCAFile || mode == generatedWrongReaderCert || mode == generatedWrongServerName ||
				mode == generatedWrongRouteDigest || mode == generatedWrongCADigest || mode == generatedWrongCredentialDigest ||
				mode == generatedWrongReaderKey || mode == generatedExpiredReaderCert || mode == generatedExpiredFeedCert ||
				mode == generatedExpiredFeedCA || mode == generatedExpiredReaderCA || mode == generatedReaderBeforeValidity ||
				mode == generatedFeedBeforeValidity || mode == generatedFeedCABeforeValidity || mode == generatedReaderCABeforeValidity ||
				mode == generatedWrongReaderEKU || mode == generatedWrongFeedEKU
			v, initial, clock, _, ports, config := currentConsumer(t, plan.I2PDestinationTLS)
			trust := v.c.Trust
			anchor := trust.OutcomeState
			baseline, err := v.p.States.VerifyState(ctx, trust.OutcomeStateEnvelope, anchor)
			if err != nil || baseline.Scope != v.f.scope ||
				baseline.Scope.EndpointDigest != i2pFixtureRoute(v.f.scope.LeafSPKIDigest, 1) {
				t.Fatalf("publisher baseline lost its I2P scope: %v", err)
			}
			publishDir := provisionDeliveryHead(t, pub.Publication{State: baseline, Anchor: anchor, Envelope: trust.OutcomeStateEnvelope})
			file, err := truststatefile.Open(publishDir)
			if err != nil {
				t.Fatal(err)
			}
			event := pub.Event{SnapshotID: anchor.SnapshotID, Revision: baseline.Revision + 1, Epoch: baseline.Epoch + 1,
				Status: "revoked", IssuedAt: clock.now, NotAfter: clock.now.Add(30 * time.Second),
				Source: pub.Source{Kind: "pod_outcome_authority", ID: trust.Authority.AuthorityID, Actor: "security_operator", ActorOID: 3, Revision: 2, RecordedAt: clock.now}}
			primary := &i2pPublicationLedger{
				snapshot: pub.Snapshot{Baseline: baseline, RootKeyDigest: anchor.RootKeyDigest, AuthorityID: trust.Authority.AuthorityID,
					Status: event.Status, Revision: event.Revision, Epoch: event.Epoch, Source: event.Source,
					IssuedAt: event.IssuedAt, NotAfter: event.NotAfter, DatabaseNow: clock.now},
				status: pubjob.Status{State: "queued", Event: event, EnqueuedAt: clock.now},
			}
			rootSigner, err := truststatecrypto.NewSigner(v.outcomeRoot, anchor.RootPublicKey, anchor.RootKeyDigest)
			if err != nil {
				t.Fatal(err)
			}
			publisher, err := pub.NewPod(pub.Ports{Store: primary, Codec: truststatecrypto.Codec{}, Signer: rootSigner, Sink: file,
				States: v.p.States, Authority: v.p.Authority, Witness: v.p.WitnessAuthority},
				pub.Config{Anchor: anchor, BaselineEnvelope: trust.OutcomeStateEnvelope, Delegation: trust.AuthorityEnvelope, AuthorityID: trust.Authority.AuthorityID})
			if err != nil {
				t.Fatal(err)
			}

			scope := job.Scope{ServiceID: "9b000000-1111-1111-1111-111111111111", IncarnationID: "9c000000-1111-1111-1111-111111111111",
				CheckpointID: config.Floor.CheckpointID, EnrollmentID: config.Floor.EnrollmentID, Purpose: current.Outcome, SnapshotID: anchor.SnapshotID}
			consumerDir := provisionDeliveryHead(t, initial.head)
			local, err := trustcheckpointfile.Open(consumerDir)
			if err != nil {
				t.Fatal(err)
			}
			ledger := &i2pDeliveryLedger{now: clock.now, status: job.Status{Scope: scope},
				floor: fence.Record{ServiceID: scope.ServiceID, IncarnationID: scope.IncarnationID, Floor: config.Floor, Head: initial.head}}
			ports.Store, err = fence.New(local, ledger, trustcheckpointfile.Codec{}, fence.Pin{ServiceID: scope.ServiceID, IncarnationID: scope.IncarnationID, Minimum: config.Floor})
			if err != nil {
				t.Fatal(err)
			}
			consumer, err := current.NewPod(ports, config)
			if err != nil {
				t.Fatal(err)
			}
			active, err := consumer.Verify(ctx, v.e, v.envelope)
			if err != nil || !active.Outcome.CISuccess || !active.Outcome.CurrentTrust || ledger.advances != 1 {
				t.Fatalf("original I2P outcome was not current before revoke: %v", err)
			}
			before := ledger.floor
			checkpointPath := filepath.Join(consumerDir, "head.json")
			oldBytes, err := os.ReadFile(checkpointPath)
			if err != nil {
				t.Fatal(err)
			}

			env := cycle.Environment{Clock: ledger, Waiter: ledger, Events: ledger}
			policy := cycle.Policy{MaxAttempts: 1, DelayMilliseconds: 1, MaxElapsedMilliseconds: 3000, AttemptMilliseconds: 2000}
			if _, err = deliverydispatch.Relay(ctx, env, policy, scope, primary, ledger); err == nil || ledger.status.State != "" {
				t.Fatal("relay queued an unconfirmed publication")
			}
			report, err := pubjob.Run(ctx, primary, i2pEventPublisher{publisher}, ledger, event.SnapshotID, event.Revision)
			if err != nil || report.State != "completed" {
				t.Fatalf("I2P revocation publication was not confirmed: %v", err)
			}
			enqueued, err := deliverydispatch.Relay(ctx, env, policy, scope, primary, ledger)
			if err != nil || enqueued.Pin.EnvelopeDigest != report.EnvelopeDigest || !enqueued.Pin.NotAfter.Equal(event.NotAfter) {
				t.Fatalf("relay lost the confirmed publication pin: %v", err)
			}

			follower := &i2pDeliveryFollower{env: env, policy: policy, read: file.Read, consumer: consumer}
			if foreignRoute {
				foreign := v.c
				signState(t, &foreign, true, func(state *offline.KeyState) {
					state.Scope.EndpointDigest = i2pFixtureRoute(v.f.scope.LeafSPKIDigest, 2)
					state.Epoch, state.Revision, state.Status = event.Epoch, event.Revision, event.Status
					state.IssuedAt, state.NotBefore, state.NotAfter = event.IssuedAt, event.IssuedAt, event.NotAfter
				}, v.outcomeRoot)
				// Model corrupt queue/feed inputs that agree on a valid signature
				// under the right root, snapshot ID and window but a foreign scope.
				body, err := json.Marshal(struct{ Envelope []byte }{foreign.Trust.OutcomeStateEnvelope})
				if err != nil {
					t.Fatal(err)
				}
				follower.read = func(context.Context) ([]byte, error) { return bytes.Clone(body), nil }
				ledger.status.Pin.EnvelopeDigest = foreign.Trust.OutcomeState.EnvelopeDigest
			}
			if mode == "expired publication" {
				ledger.now, clock.now = event.NotAfter, event.NotAfter
			}
			var checkWire func(int32)
			switch mode {
			case generatedPair, generatedForeignRoute, generatedSAMRefused, generatedWrongServerPin, generatedWrongReaderPin,
				generatedWrongDestination, generatedReboundDestination, generatedWrongSAMAddress, generatedWrongCAFile, generatedWrongReaderCert,
				generatedWrongServerName, generatedWrongRouteDigest, generatedWrongCADigest, generatedWrongCredentialDigest,
				generatedWrongReaderKey, generatedExpiredReaderCert, generatedExpiredFeedCert, generatedExpiredFeedCA,
				generatedExpiredReaderCA, generatedReaderBeforeValidity, generatedFeedBeforeValidity, generatedFeedCABeforeValidity,
				generatedReaderCABeforeValidity, generatedWrongReaderEKU, generatedWrongFeedEKU:
				ctx, follower.read, checkWire = generatedI2PTransport(t, ctx, fixture, scope, config.Floor, policy, follower.read, mode)
			}
			status, err := job.RunNext(ctx, ledger, follower, env, policy, scope)
			if checkWire != nil {
				if transportRefused {
					checkWire(0)
				} else {
					checkWire(1)
				}
			}
			saved, readErr := os.ReadFile(checkpointPath)
			if readErr != nil {
				t.Fatal(readErr)
			}
			if foreignRoute || transportRefused {
				wantAdoptions := 1
				if transportRefused {
					wantAdoptions = 0
				}
				if err == nil || status != (job.Status{}) || ledger.status.State != "attention_required" ||
					follower.adoptions != wantAdoptions || ledger.floor.Floor != before.Floor ||
					ledger.advances != 1 || !bytes.Equal(saved, oldBytes) {
					t.Fatalf("run-next did not safely reject %s: state=%s adoptions=%d advances=%d checkpoint unchanged=%t error=%v",
						mode, ledger.status.State, follower.adoptions, ledger.advances, bytes.Equal(saved, oldBytes), err)
				}
				return
			}
			if mode == "expired publication" {
				if err == nil || status != (job.Status{}) || ledger.status.State != "queued" ||
					follower.pin != (current.DeliveryPin{}) || ledger.floor.Floor != before.Floor ||
					ledger.advances != 1 || !bytes.Equal(saved, oldBytes) {
					t.Fatal("run-next used a publication at the exclusive expiry boundary")
				}
				body, err := file.Read(ctx)
				if err != nil {
					t.Fatal(err)
				}
				receipt, err := consumer.AdoptDelivery(ctx, enqueued.Pin, body)
				if err == nil || receipt != (current.Receipt{}) || ledger.floor.Floor != before.Floor || ledger.advances != 1 {
					t.Fatal("historical feed bytes at expiry advanced the independent floor")
				}
				return
			}

			disk, errDisk := (trustcheckpointfile.Codec{}).DecodeHead(saved)
			if err != nil || errDisk != nil || status.State != "completed" || !status.Pin.Equal(enqueued.Pin) ||
				status.Result != (job.Result{Sequence: before.Floor.Sequence + 1, Digest: ledger.floor.Floor.Digest}) ||
				disk.Sequence != status.Result.Sequence || follower.adoptions != 1 || ledger.advances != 2 ||
				!bytes.Equal(disk.OutcomeEnvelope, primary.snapshot.Envelope) || !bytes.Equal(disk.WitnessEnvelope, initial.head.WitnessEnvelope) {
				t.Fatalf("run-next did not confirm one exact adoption: %v %v", err, errDisk)
			}
			if r, err := consumer.Verify(ctx, v.e, v.envelope); err == nil || r != (current.PodResult{}) || ledger.advances != 2 {
				t.Fatal("current consumer accepted the I2P outcome after delivery")
			}
			if _, err = job.RunNext(ctx, ledger, follower, env, policy, scope); err == nil || ledger.advances != 2 {
				t.Fatal("completed delivery was replayed")
			}
			if err = os.WriteFile(checkpointPath, oldBytes, 0600); err != nil {
				t.Fatal(err)
			}
			if r, err := consumer.Verify(ctx, v.e, v.envelope); err == nil || r != (current.PodResult{}) || ledger.advances != 2 {
				t.Fatal("old checkpoint bypassed the retained floor")
			}
		})
	}
}
