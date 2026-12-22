//go:build linux && floorpostgres

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/json"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"

	policy "pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	consumer "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
)

// policyReader enrolls a read-only login on its own primary using the policy
// identity retained by the verifier. The floor and feed have different CAs.
func (db torTestFloor) policyReader(t *testing.T, h pod.Head) policy.HeadPin {
	t.Helper()
	db.migrate(t, "policyhead", "001_current_capsule.sql")
	const enroll = `BEGIN;
		CREATE ROLE reader LOGIN;
		GRANT aprime_policy_head_reader TO reader;
		ALTER ROLE reader SET log_statement='all';
		INSERT INTO policy_head_core.identity VALUES(true,1,$1,$2);
		INSERT INTO policy_head_core.enrollments VALUES($3,$4);
		INSERT INTO policy_head_core.history(enrollment_id,revision,payload_digest,active) VALUES($3,$5,$6,true);
		INSERT INTO policy_head_core.heads VALUES($3,$5);
		INSERT INTO policy_head_core.principals SELECT rolname,oid,$3,'executor_policy_v2_reader' FROM pg_roles WHERE rolname='reader';
		COMMIT;`
	if _, err := db.admin.Exec(t.Context(), enroll, pgx.QueryExecModeSimpleProtocol, h.ServiceID, h.IncarnationID,
		h.EnrollmentID, h.PolicyID, h.Revision, h.Digest); err != nil {
		t.Fatal(err)
	}
	return policy.HeadPin{ServiceID: h.ServiceID, IncarnationID: h.IncarnationID, EnrollmentID: h.EnrollmentID,
		PolicyID: h.PolicyID, MinimumRevision: h.Revision, MinimumDigest: h.Digest}
}

// recoveryProfile registers the second fixture certificate for one read-only
// recovery login. The writer profile continues to use its original certificate.
func (db torTestFloor) recoveryProfile(t *testing.T, c consumer.Config) consumer.Config {
	t.Helper()
	const enroll = `BEGIN;
		CREATE ROLE checkpoint_recovery LOGIN;
		GRANT aprime_floor_recovery TO checkpoint_recovery;
		ALTER ROLE checkpoint_recovery SET log_statement='all';
		INSERT INTO floor_core.principals SELECT rolname,oid,$1,$2,$3,$4,'recovery'
		  FROM pg_roles WHERE rolname='checkpoint_recovery';
		COMMIT;`
	if _, err := db.admin.Exec(t.Context(), enroll, pgx.QueryExecModeSimpleProtocol, c.FloorAuthority.ServiceID,
		c.FloorAuthority.IncarnationID, c.Floor.CheckpointID, c.Floor.EnrollmentID); err != nil {
		t.Fatal(err)
	}
	d := &c.FloorAuthority.Database
	d.User = "checkpoint_recovery"
	dir := filepath.Dir(d.TLS.CertificateFile)
	d.TLS.CertificateFile, d.TLS.KeyFile = filepath.Join(dir, "intruder.pem"), filepath.Join(dir, "intruder.key")
	return c
}

// checkpointPostmaster identifies a PostgreSQL server by its system identifier, start
// time and process ID. The recovery experiment uses these observations to distinguish a
// process restart from a change in the stored checkpoint.
type checkpointPostmaster struct {
	SystemID string
	Started  time.Time
	PID      int
}

func (db torTestFloor) postmaster(t *testing.T) checkpointPostmaster {
	t.Helper()
	var s checkpointPostmaster
	if err := db.admin.QueryRow(t.Context(), "SELECT system_identifier::text, pg_postmaster_start_time() FROM pg_control_system()").Scan(&s.SystemID, &s.Started); err != nil {
		t.Fatal(err)
	}
	line, _, _ := strings.Cut(string(pgFixtureRead(t, filepath.Join(db.data, "postmaster.pid"))), "\n")
	var err error
	if s.PID, err = strconv.Atoi(line); err != nil || s.PID <= 0 {
		t.Fatalf("invalid postmaster PID %q", line)
	}
	return s
}

func (db *torTestFloor) restart(t *testing.T) {
	t.Helper()
	before := db.postmaster(t)
	config := db.admin.Config()
	if err := db.admin.Close(t.Context()); err != nil {
		t.Fatal(err)
	}
	cmd := exec.CommandContext(t.Context(), "pg_ctl", "-D", db.data, "-l", db.log, "-m", "fast", "-w", "-t", "8", "restart")
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("restart private floor: %v: %s", err, out)
	}
	db.reconnect(t, config)
	after := db.postmaster(t)
	logTorRecord(t, "floor_restart", map[string]any{"before": before, "after": after})
	checkPostmasterRestart(t, before, after)
}

func (db *torTestFloor) reconnect(t *testing.T, config *pgx.ConnConfig) {
	t.Helper()
	conn, err := pgx.ConnectConfig(t.Context(), config)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		ctx, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = conn.Close(ctx)
	})
	db.admin = conn
}

func checkPostmasterRestart(t *testing.T, before, after checkpointPostmaster) {
	t.Helper()
	if before.SystemID == "" || after.SystemID != before.SystemID || after.PID == before.PID || !after.Started.After(before.Started) {
		t.Fatal("expected the same primary data directory with a new postmaster")
	}
}

// checkpointCalls counts observed floor reads and advances, recovery operations, policy
// reads and delivery-job calls. The report can attribute state changes and unexpected
// extra work to the corresponding database operation.
type checkpointCalls struct {
	FloorReads, Advances, Recoveries, PolicyReads, JobReads, Claims, Reports int
}

// checkpointRun joins one child invocation and time interval with the database identity
// before and after it, observed call counts, HTTP GETs and PostgreSQL logs. Assertions
// compare these independent observations with the requested trust or recovery phase.
type checkpointRun struct {
	Phase, Login        string
	Started, Finished   time.Time
	Client              torWorkerRun
	Before, After       torQueueSnapshot
	Calls               checkpointCalls
	GETs                int32
	FloorLog, PolicyLog string
}

// checkpointTrial brackets one native process with operator snapshots and raw
// SQL from two separate primaries. The network counters observe only the local feed.
type checkpointTrial struct {
	floor, head      torTestFloor
	id, file, config string
	feed             *generatedFeed
}

func (s checkpointTrial) run(t *testing.T, phase, login string, client torPostgresWorker, args ...string) checkpointRun {
	t.Helper()
	r := checkpointRun{Phase: phase, Login: login, Before: s.floor.snapshot(t, s.id, s.file)}
	floorLog, headLog := pgFixtureRead(t, s.floor.log), pgFixtureRead(t, s.head.log)
	reads := s.feed.calls.Load()
	r.Started = time.Now().UTC()
	r.Client = client.run(t, args...)
	r.Finished = time.Now().UTC()
	r.GETs = s.feed.calls.Load() - reads
	var floor, head []string
	r.FloorLog, floor = s.floor.auditLogin(t, floorLog, login)
	r.PolicyLog, head = s.head.auditWindow(t, headLog)
	for _, line := range head {
		if strings.Contains(line, "policy_head_api.current_head(") {
			r.Calls.PolicyReads++
		}
	}
	r.Calls.FloorReads, r.Calls.Advances = countTorSQL(floor, "read_head"), countTorSQL(floor, "advance_head")
	r.Calls.Recoveries, r.Calls.JobReads = countTorSQL(floor, "recover_head"), countTorSQL(floor, "read_delivery_job")
	r.Calls.Claims, r.Calls.Reports = countTorSQL(floor, "claim_delivery_job"), countTorSQL(floor, "report_delivery_job")
	r.After = s.floor.snapshot(t, s.id, s.file)
	logTorRecord(t, "checkpoint_run", r)
	return r
}

func (r checkpointRun) expect(t *testing.T, exit, connections int, calls checkpointCalls) {
	t.Helper()
	if r.Client.Exit != exit || r.Calls != calls || r.Client.TCP != connections || r.Client.SOCKSConnect != connections || int(r.GETs) != connections {
		t.Fatalf("%s: exit=%d, SQL=%+v, proxy TCP/CONNECT and service GET=%d/%d/%d; want %d, %+v, %d each. stderr=%s",
			r.Phase, r.Client.Exit, r.Calls, r.Client.TCP, r.Client.SOCKSConnect, r.GETs, exit, calls, connections, r.Client.Stderr)
	}
}

func (r checkpointRun) trusted(t *testing.T, p torJobPublication, previous int64) time.Time {
	t.Helper()
	r.expect(t, 0, 0, checkpointCalls{FloorReads: 2, Advances: 1, PolicyReads: 3})
	var v current.PodResult
	if json.Unmarshal([]byte(r.Client.Stdout), &v) != nil || !v.Outcome.CurrentTrust || !v.Outcome.CISuccess ||
		v.Outcome.Head != p.verifier.e.Pod.Head || v.Outcome.EnvelopeDigest != outcomecrypto.Digest(p.verifier.envelope) ||
		!v.Checkpoint.CheckedDuring(r.Started, r.Finished) || !r.Finished.Before(v.Outcome.ValidUntil) ||
		v.Checkpoint.Outcome.Status != "active" || v.Checkpoint.Outcome.Revision != 3 ||
		r.Before.FloorSequence != previous || r.Before.HistoryRows != previous ||
		r.After.FloorSequence != previous+1 || r.After.HistoryRows != previous+1 ||
		v.Checkpoint.Floor.Sequence != r.After.FloorSequence || v.Checkpoint.Floor.Digest != r.After.FloorDigest ||
		r.After.LocalDigest != r.After.FloorDigest || r.After.State != "queued" || r.After.Claims != 0 || r.After.Reports != 0 {
		t.Fatalf("%s: missing fresh current verdict or matching persisted receipt", r.Phase)
	}
	return v.Outcome.ValidUntil
}

func (r checkpointRun) refused(t *testing.T, validUntil time.Time, want error, calls checkpointCalls) {
	t.Helper()
	r.expect(t, 1, 0, calls)
	if r.Client.Stdout != "" || strings.TrimSpace(r.Client.Stderr) != want.Error() || r.Before != r.After || !r.Finished.Before(validUntil) {
		t.Fatalf("%s: expected the named refusal inside the positive validity window with both stores untouched", r.Phase)
	}
}

// checkpointPair gives two receivers the same signed report, initial state and
// policy primary. Each owns its own floor, queue and file. Only the main worker
// is invoked for delivery, so the other receiver can serve as a pending control.
type checkpointPair struct {
	main, control                        checkpointTrial
	worker, verifier                     torPostgresWorker
	publication                          torJobPublication
	served                               *atomic.Pointer[torFeedRead]
	expected, envelope, follow, recovery string
}

func newCheckpointPair(t *testing.T) checkpointPair {
	t.Helper()
	worker, cfg, server := newTorPostgresWorker(t)
	control := cfg
	mainFloor, activeFloor := startTorTestFloor(t, &cfg), startTorTestFloor(t, &control)
	head := &cfg.Fetch.Consumer.HeadAuthority
	head.Database.TLS.ServerName = "policy.checkpoint.fixture.test"
	headDB := startTorTestPrimary(t, &head.Database)
	p := issueTorJobPublication(t, mainFloor)
	head.Pin = headDB.policyReader(t, p.verifier.e.Pod.Head)
	control.Fetch.Consumer.HeadAuthority = *head
	id, file := p.enqueue(t, mainFloor, &cfg)
	other, controlFile := p.enqueue(t, activeFloor, &control)
	feed, served := worker.startObservedFeed(t, server, p.pin.SnapshotID, p.source.Read)
	verifier := worker
	verifier.binary = os.Getenv("APRIME_CURRENT_VERIFIER")
	if !filepath.IsAbs(verifier.binary) {
		t.Fatal("APRIME_CURRENT_VERIFIER must name the built aprime-pod-outcome-current executable")
	}
	dir := t.TempDir()
	write := func(name string, value any) string {
		t.Helper()
		path := filepath.Join(dir, name)
		writeGeneratedJSON(t, path, value)
		return path
	}
	config := write("current.json", cfg.Fetch.Consumer)
	expected := write("expected.json", p.verifier.e)
	envelope := pgFixtureWrite(t, filepath.Join(dir, "outcome.json"), p.verifier.envelope)
	recovery := mainFloor.recoveryProfile(t, cfg.Fetch.Consumer)
	recoveryConfig := write("recovery.json", recovery)
	old := pgFixtureRead(t, file)
	if id == other || !bytes.Equal(old, pgFixtureRead(t, controlFile)) || outcomecrypto.Digest(old) != p.minimum.Digest {
		t.Fatal("both independent receivers must start with the same enrolled active checkpoint")
	}
	floorSystem, controlSystem, policySystem := mainFloor.postmaster(t), activeFloor.postmaster(t), headDB.postmaster(t)
	if floorSystem.SystemID == controlSystem.SystemID || floorSystem.SystemID == policySystem.SystemID || controlSystem.SystemID == policySystem.SystemID {
		t.Fatal("the floor, independent active control and policy must use different PostgreSQL primaries")
	}
	fileDigest := func(path string) string { return outcomecrypto.Digest(pgFixtureRead(t, path)) }
	writerTLS := cfg.Fetch.Consumer.FloorAuthority.Database.TLS
	writerCert, recoveryCert := fileDigest(writerTLS.CertificateFile), fileDigest(recovery.FloorAuthority.Database.TLS.CertificateFile)
	floorCA, policyCA := fileDigest(writerTLS.CAFile), fileDigest(head.Database.TLS.CAFile)
	if writerCert == recoveryCert || floorCA == policyCA {
		t.Fatal("expected separate recovery credentials and independently issued policy credentials")
	}
	logTorRecord(t, "checkpoint_inputs", map[string]any{"job": id, "control_job": other, "pin": p.pin,
		"active_checkpoint": old, "report": p.verifier.envelope, "report_digest": outcomecrypto.Digest(p.verifier.envelope),
		"authority": p.verifier.c.Trust.AuthorityEnvelope, "expected": pgFixtureRead(t, expected), "expected_digest": fileDigest(expected),
		"state_root": p.verifier.c.Trust.OutcomeState.RootPublicKey, "head": p.verifier.e.Pod.Head,
		"policy_endpoint": net.JoinHostPort(head.Database.Address, strconv.Itoa(int(head.Database.Port))),
		"feed_endpoint":   cfg.Fetch.Feed.Tor.Endpoint, "socks_address": cfg.Fetch.Feed.Tor.SOCKSAddress,
		"writer_cert_pem_digest": writerCert, "recovery_cert_pem_digest": recoveryCert, "floor_ca_pem_digest": floorCA, "policy_ca_pem_digest": policyCA,
		"floor_system": floorSystem, "control_system": controlSystem, "policy_system": policySystem})
	return checkpointPair{
		main:    checkpointTrial{floor: mainFloor, head: headDB, id: id, file: file, config: config, feed: feed},
		control: checkpointTrial{floor: activeFloor, head: headDB, id: other, file: controlFile, config: write("control.json", control.Fetch.Consumer), feed: feed},
		worker:  worker, verifier: verifier, publication: p, served: served, expected: expected,
		envelope: envelope, follow: write("follow.json", cfg), recovery: recoveryConfig,
	}
}

func (pair checkpointPair) verify(t *testing.T, receiver checkpointTrial, phase string) checkpointRun {
	t.Helper()
	return receiver.run(t, phase, "reader", pair.verifier, "verify", receiver.config, pair.expected, pair.envelope)
}

// deliver requires the native completion receipt and retained bytes to agree
// with the revocation actually returned by the authenticated HTTP handler.
func (pair checkpointPair) deliver(t *testing.T) (checkpointRun, []byte) {
	t.Helper()
	main, p := pair.main, pair.publication
	sent := main.run(t, "delivery", "reader", pair.worker, "run-next", pair.follow, current.Outcome)
	sent.expect(t, 0, 1, checkpointCalls{FloorReads: 2, Advances: 1, JobReads: 1, Claims: 1, Reports: 1})
	signed := p.checkServed(t, main.id, pair.served.Load(), "revoked")
	denial := main.floor.retainedBytes(t, sent.After)
	decoded, err := (trustcheckpointfile.Codec{}).DecodeHead(denial)
	var status job.Status
	if err != nil || !bytes.Equal(decoded.OutcomeEnvelope, signed) || !bytes.Equal(denial, pgFixtureRead(t, main.file)) ||
		json.Unmarshal([]byte(sent.Client.Stdout), &status) != nil || !status.Valid() || !status.Pin.Equal(p.pin) ||
		status.State != "completed" || status.PreviousSequence != 2 || status.Result.Sequence != 3 ||
		status.Result.Digest != outcomecrypto.Digest(denial) || sent.After.FloorDigest != status.Result.Digest ||
		sent.After.State != "completed" || sent.After.FloorSequence != 3 || sent.After.HistoryRows != 3 || sent.After.Claims != 1 || sent.After.Reports != 1 {
		t.Fatal("delivery did not retain the exact signed revocation at checkpoint 3")
	}
	return sent, denial
}

// TestTorWorkerPostgresCheckpointRecovery compares the same current report
// before and after signed delivery, a floor restart, restoring the old local
// file and explicit read-only recovery. A second enrolled floor keeps the
// identical old file as a positive control after all the refusal cases.
func TestTorWorkerPostgresCheckpointRecovery(t *testing.T) {
	pair := newCheckpointPair(t)
	main, p := pair.main, pair.publication
	id, file := main.id, main.file
	old := pgFixtureRead(t, file)
	validUntil := pair.verify(t, main, "active_before").trusted(t, p, 1)
	sent, denial := pair.deliver(t)
	main.floor.restart(t)
	if now := main.floor.snapshot(t, id, file); now != sent.After || !bytes.Equal(main.floor.retainedBytes(t, now), denial) {
		t.Fatal("durable floor or completed job changed across PostgreSQL restart")
	}
	oneRead := checkpointCalls{FloorReads: 1}
	pair.verify(t, main, "revoked_after_restart").refused(t, validUntil, current.ErrCurrent, oneRead)
	pgFixtureWrite(t, file, old)
	rolled := pair.verify(t, main, "old_local_file")
	rolled.refused(t, validUntil, current.ErrCurrent, oneRead)
	want := sent.After
	want.LocalDigest = p.minimum.Digest
	if rolled.Before != want || !bytes.Equal(pgFixtureRead(t, file), old) {
		t.Fatal("the rollback case must use the original file beside the retained denial")
	}
	unauthorized := main.run(t, "recover_with_writer", "reader", pair.verifier, "recover", main.config)
	unauthorized.refused(t, validUntil, fence.ErrFence, checkpointCalls{})
	// PostgreSQL rejects this call before execution. STATEMENT identifies the
	// attempted function; it must not be counted as an executed recovery read.
	const writer = "] reader@postgres/aprime-independent-floor/v1 "
	if strings.Count(unauthorized.FloorLog, writer+"ERROR:  permission denied for function recover_head") != 1 ||
		strings.Count(unauthorized.FloorLog, writer+"STATEMENT:  SELECT * FROM floor_api.recover_head(") != 1 {
		t.Fatal("missing the writer's PostgreSQL permission error for the attempted recovery")
	}
	repaired := main.run(t, "recover", "checkpoint_recovery", pair.verifier, "recover", pair.recovery)
	repaired.expect(t, 0, 0, checkpointCalls{Recoveries: 2})
	var receipt current.Receipt
	if json.Unmarshal([]byte(repaired.Client.Stdout), &receipt) != nil || receipt.Floor != (current.Floor{
		CheckpointID: p.minimum.CheckpointID, EnrollmentID: p.minimum.EnrollmentID, Sequence: 3, Digest: sent.After.FloorDigest}) ||
		receipt.Outcome.Status != "revoked" || receipt.Outcome.Revision != p.pin.Revision || receipt.Outcome.EnvelopeDigest != p.pin.EnvelopeDigest ||
		repaired.Before != want || repaired.After != sent.After || !bytes.Equal(pgFixtureRead(t, file), denial) {
		t.Fatal("explicit recovery did not restore the exact signed floor to the local file")
	}
	logTorRecord(t, "checkpoint_recovered", map[string]any{"job": id, "postgres": main.floor.retainedBytes(t, repaired.After), "file": pgFixtureRead(t, file)})
	pair.verify(t, main, "revoked_after_recover").refused(t, validUntil, current.ErrCurrent, oneRead)
	last := pair.verify(t, pair.control, "matching_old_floor")
	if last.Before.LocalDigest != p.minimum.Digest || last.Before.FloorDigest != p.minimum.Digest || !last.trusted(t, p, 1).Equal(validUntil) {
		t.Fatal("matching active control did not confirm the same report and validity window")
	}
}
