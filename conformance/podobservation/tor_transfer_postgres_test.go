//go:build linux && floorpostgres

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/json"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	follow "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
)

// torFeedRead records the bytes selected by the HTTPS handler for an authenticated GET.
// The timestamp is taken at the server before the response is written.
type torFeedRead struct {
	at   time.Time
	body []byte
}

// startObservedFeed records the response chosen by the production HTTPS handler.
// The proxy forwards TLS to this endpoint. An observed read follows an authenticated GET.
func (w *torPostgresWorker) startObservedFeed(t *testing.T, server securetls.ServerOptions, stream string, read func(context.Context) ([]byte, error)) (*generatedFeed, *atomic.Pointer[torFeedRead]) {
	t.Helper()
	var served atomic.Pointer[torFeedRead]
	feed := &generatedFeed{read: func(ctx context.Context) ([]byte, error) {
		body, err := read(ctx)
		if err == nil {
			served.Store(&torFeedRead{time.Now().UTC(), body})
		}
		return body, err
	}}
	tls, err := securetls.Server(server)
	if err != nil {
		t.Fatal(err)
	}
	w.backendPort = startLoopbackFeed(t, truststatehttp.ServerOptions{Address: "127.0.0.1", ServerName: w.name,
		AuthorityPort: 443, StreamID: stream, TLS: tls}, feed, true)
	return feed, &served
}

// torTransferStep captures one transfer phase's command, job and checkpoint evidence with
// observed client output, service GETs and database operations. LogOffset identifies the
// PostgreSQL log interval used to attribute measured calls to that phase.
type torTransferStep struct {
	Phase, Command, JobID, CheckpointEnvelope string
	Before, After                             torQueueSnapshot
	Client                                    torWorkerRun
	GETs                                      int32
	Reads, Claims, Advances, Reports          int
	LogOffset                                 int
	PostgresLog                               string
}

// retainedTorHead compares the actual history bytes selected by the current head
// with the file on the receiver, independently of the worker's stdout and report.
func retainedTorHead(t *testing.T, db torTestFloor, s torQueueSnapshot, checkpoint string, phase string) current.Head {
	t.Helper()
	raw := db.retainedBytes(t, s)
	local := pgFixtureRead(t, checkpoint)
	h, err := (trustcheckpointfile.Codec{}).DecodeHead(raw)
	if err != nil || h.Sequence != s.FloorSequence || outcomecrypto.Digest(raw) != s.FloorDigest ||
		s.LocalDigest != s.FloorDigest || !bytes.Equal(raw, local) {
		t.Fatalf("retained floor and local checkpoint disagree for job %s at sequence %d", s.JobID, s.FloorSequence)
	}
	if phase == "first" {
		logTorRecord(t, "checkpoint_bytes", map[string]any{"job_id": s.JobID, "postgres_body": raw, "local_file": local})
	}
	return h
}

func (db torTestFloor) retainedBytes(t *testing.T, s torQueueSnapshot) []byte {
	t.Helper()
	const query = `SELECT h.body FROM floor_core.delivery_jobs j
	    JOIN floor_core.heads f USING(service_id,incarnation_id,checkpoint_id,enrollment_id)
	    JOIN floor_core.history h USING(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence)
	    WHERE j.job_id=$1::uuid AND h.sequence=$2`
	var raw []byte
	if err := db.admin.QueryRow(t.Context(), query, s.JobID, s.FloorSequence).Scan(&raw); err != nil {
		t.Fatal(err)
	}
	return raw
}

func (p torJobPublication) checkServed(t *testing.T, jobID string, r *torFeedRead, wantStatus string) []byte {
	t.Helper()
	if r == nil {
		t.Fatal("expected a response from the HTTPS handler")
	}
	envelope, err := (trustcheckpointfile.Codec{}).PublicationEnvelope(r.body)
	if err != nil {
		t.Fatal(err)
	}
	a := p.verifier.c.Trust.OutcomeState
	wantDigest, revision := a.EnvelopeDigest, a.MinimumRevision
	if wantStatus == "revoked" {
		wantDigest, revision = p.pin.EnvelopeDigest, p.pin.Revision
	}
	a.EnvelopeDigest = outcomecrypto.Digest(envelope)
	s, err := p.verifier.p.States.VerifyState(t.Context(), envelope, a)
	if err != nil || s.SnapshotID != p.pin.SnapshotID || s.Purpose != p.pin.Purpose ||
		r.at.Before(s.NotBefore) || r.at.Before(s.IssuedAt) || !r.at.Before(s.NotAfter) || !p.pin.LiveAt(r.at) {
		t.Fatalf("handler returned a state outside the enrolled stream or signed window: %+v at %s (%v)", s, r.at, err)
	}
	logTorRecord(t, "served", map[string]any{"job_id": jobID, "at": r.at, "body": r.body, "bytes": len(r.body),
		"body_digest": outcomecrypto.Digest(r.body), "status": s.Status, "revision": s.Revision,
		"envelope_digest": a.EnvelopeDigest, "issued_at": s.IssuedAt, "not_after": s.NotAfter})
	if s.Status != wantStatus || s.Revision != revision || a.EnvelopeDigest != wantDigest {
		t.Fatalf("HTTPS served signed %s revision %d (%s); want %s revision %d (%s)",
			s.Status, s.Revision, a.EnvelopeDigest, wantStatus, revision, wantDigest)
	}
	return envelope
}

func checkIdleTorWorker(t *testing.T, step torTransferStep) {
	t.Helper()
	if step.Reads != 1 || step.Claims != 0 || step.Advances != 0 || step.Reports != 0 || step.Before != step.After ||
		step.Client.TCP != 0 || step.Client.SOCKSConnect != 0 || step.GETs != 0 {
		t.Fatalf("%s changed the queue, receiver or network", step.Phase)
	}
}

// TestTorWorkerPostgresSignedDelivery feeds two enrolled receivers the same live
// job pin over one SOCKS/mTLS endpoint. A signed older response must leave the
// checkpoint intact. The exact response must reach both the floor and the file.
func TestTorWorkerPostgresSignedDelivery(t *testing.T) {
	worker, oldConfig, server := newTorPostgresWorker(t)
	exactConfig := oldConfig
	oldDB := startTorTestFloor(t, &oldConfig)
	exactDB := startTorTestFloor(t, &exactConfig)
	p := issueTorJobPublication(t, exactDB)
	read, release := laggedReplica(p.source, p.active)
	feed, served := worker.startObservedFeed(t, server, p.pin.SnapshotID, read)
	logTorRecord(t, "delivery_enrollment", map[string]any{"pin": p.pin, "initial_floor": p.minimum,
		"active_envelope_digest": p.verifier.c.Trust.OutcomeState.EnvelopeDigest, "root_public_key": p.verifier.c.Trust.OutcomeState.RootPublicKey,
		"endpoint": oldConfig.Fetch.Feed.Tor.Endpoint, "socks_address": oldConfig.Fetch.Feed.Tor.SOCKSAddress,
		"server_spki": oldConfig.Fetch.Feed.Tor.TLS.LeafSPKIDigest})
	for _, arm := range []struct {
		name, signed, final string
		cfg                 follow.FollowConfig
		db                  torTestFloor
	}{{"previous_revision", "active", "attention_required", oldConfig, oldDB},
		{"pinned_revision", "revoked", "completed", exactConfig, exactDB}} {
		t.Run(arm.name, func(t *testing.T) {
			id, checkpoint := p.enqueue(t, arm.db, &arm.cfg)
			path := filepath.Join(t.TempDir(), "follow.json")
			writeGeneratedJSON(t, path, arm.cfg)
			step := func(phase, command string) (torTransferStep, current.Head) {
				t.Helper()
				s := torTransferStep{Phase: phase, Command: command, JobID: id, Before: arm.db.snapshot(t, id, checkpoint)}
				served.Store(nil)
				gets := feed.calls.Load()
				mark := pgFixtureRead(t, arm.db.log)
				s.Client = worker.run(t, command, path, current.Outcome)
				window, sql := arm.db.auditWindow(t, mark)
				s.PostgresLog, s.LogOffset = window, len(mark)
				s.GETs = feed.calls.Load() - gets
				s.Reads, s.Claims = countTorSQL(sql, "read_delivery_job"), countTorSQL(sql, "claim_delivery_job")
				s.Advances, s.Reports = countTorSQL(sql, "advance_head"), countTorSQL(sql, "report_delivery_job")
				s.After = arm.db.snapshot(t, id, checkpoint)
				h := retainedTorHead(t, arm.db, s.After, checkpoint, phase)
				s.CheckpointEnvelope = outcomecrypto.Digest(h.OutcomeEnvelope)
				logTorRecord(t, "delivery_step", s)
				return s, h
			}
			if arm.final == "completed" {
				release()
			}
			first, h := step("first", "run-next")
			initial := torQueueSnapshot{JobID: id, State: "queued", Revision: p.pin.Revision, HistoryRows: 1,
				FloorSequence: p.minimum.Sequence, LocalDigest: p.minimum.Digest, FloorDigest: p.minimum.Digest}
			if first.Before != initial {
				t.Fatalf("initial queue and receiver: got %+v, want %+v", first.Before, initial)
			}
			response := served.Load()
			envelope := p.checkServed(t, id, response, arm.signed)
			if first.After.State != arm.final {
				t.Fatalf("database job %s ended in %s, want %s", id, first.After.State, arm.final)
			}
			if first.After.JobID != id || first.After.Revision != p.pin.Revision ||
				first.After.Claims != 1 || first.After.Reports != 1 || first.Reads != 1 || first.Claims != 1 || first.Reports != 1 ||
				first.Client.TCP != 1 || first.Client.SOCKSConnect != 1 || first.GETs != 1 || !bytes.Equal(h.WitnessEnvelope, p.initial.WitnessEnvelope) {
				t.Fatalf("expected one claim, exact-domain CONNECT, authenticated GET and report ending in %s", arm.final)
			}
			release() // The repeat always runs after the same endpoint has the pinned revision.
			retry, _ := step("repeat", "run-next")
			inspect, _ := step("status", "status")
			checkIdleTorWorker(t, retry)
			checkIdleTorWorker(t, inspect)
			var status job.Status
			if retry.Before != first.After || inspect.Before != retry.After || retry.Client.Exit != 1 || retry.Client.Stdout != "" ||
				!strings.Contains(retry.Client.Stderr, job.ErrJob.Error()) || inspect.Client.Exit != 0 ||
				json.Unmarshal([]byte(inspect.Client.Stdout), &status) != nil || !status.Valid() || !status.Pin.Equal(p.pin) ||
				status.State != arm.final || status.Worker != arm.cfg.Fetch.Consumer.FloorAuthority.Database.User ||
				status.PreviousSequence != first.Before.FloorSequence || response.at.Before(status.ClaimedAt) || response.at.After(status.ReportedAt) ||
				status.Scope.CheckpointID != h.CheckpointID || status.Scope.EnrollmentID != h.EnrollmentID {
				t.Fatal("subsequent native processes did not confirm the same terminal job")
			}
			if arm.final == "completed" {
				var emitted job.Status
				if first.Client.Exit != 0 || json.Unmarshal([]byte(first.Client.Stdout), &emitted) != nil || emitted != status ||
					!strings.Contains(first.Client.Stderr, `"Stage":"adoption-confirmed"`) ||
					first.Advances != 1 || first.After.HistoryRows != 2 || h.Sequence != p.minimum.Sequence+1 ||
					!bytes.Equal(h.OutcomeEnvelope, envelope) || first.After.FloorDigest == p.minimum.Digest ||
					status.Result != (job.Result{Sequence: h.Sequence, Digest: first.After.FloorDigest}) {
					t.Fatal("completed delivery lacks the exact signed denial or confirmed floor receipt")
				}
			} else if first.Client.Exit != 1 || first.Client.Stdout != "" || !strings.Contains(first.Client.Stderr, job.ErrJob.Error()) ||
				!strings.Contains(first.Client.Stderr, `"Stage":"adoption-rejected-or-uncertain"`) ||
				first.Advances != 0 || first.After.HistoryRows != 1 || h.Sequence != p.minimum.Sequence ||
				first.After.FloorDigest != p.minimum.Digest || !bytes.Equal(h.OutcomeEnvelope, p.initial.OutcomeEnvelope) ||
				status.Result != (job.Result{}) {
				t.Fatal("older signed response was accepted or changed the checkpoint")
			}
		})
	}
}
