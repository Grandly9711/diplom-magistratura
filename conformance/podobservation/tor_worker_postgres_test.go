//go:build linux && floorpostgres

package podobservation_test

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	job "pipeline-tool/internal/aprime/application/deliveryjob"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	cycle "pipeline-tool/internal/aprime/application/truststatecycle"
	consumer "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
	follow "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
	"pipeline-tool/internal/aprime/plan"
)

// torWorkerRun records a worker process's PID, exit code and output together with
// accepted TCP and parsed SOCKS connections. The test can distinguish a worker's early
// refusal from a proxy or protocol failure.
type torWorkerRun struct {
	PID, Exit         int
	Stdout, Stderr    string
	TCP, SOCKSConnect int
}

// torPostgresWorker invokes the native CLI against one observed SOCKS listener.
// A zero backend port makes the listener refuse a fully parsed CONNECT.
type torPostgresWorker struct {
	binary, name string
	proxy        *net.TCPListener
	backendPort  uint16
}

func newTorPostgresWorker(t *testing.T) (torPostgresWorker, follow.FollowConfig, securetls.ServerOptions) {
	t.Helper()
	binary := os.Getenv("APRIME_DELIVERY_WORKER")
	if !filepath.IsAbs(binary) {
		t.Fatal("APRIME_DELIVERY_WORKER must name the absolute path to the built delivery-job CLI")
	}
	proxy, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = proxy.Close() })
	cfg, server := torWorkerConfig(t, proxy.Addr().String())
	cfg.Policy = cycle.Policy{MaxAttempts: 1, DelayMilliseconds: 1, AttemptMilliseconds: 2000, MaxElapsedMilliseconds: 3000}
	return torPostgresWorker{binary: binary, name: cfg.Fetch.Feed.Tor.TLS.ServerName, proxy: proxy}, cfg, server
}

func (w torPostgresWorker) run(t *testing.T, args ...string) torWorkerRun {
	t.Helper()
	var tcp int
	var connects atomic.Int32
	finished, done := make(chan struct{}), make(chan error, 1)
	go func() {
		var serveErr error
		err := observeTorConnections(w.proxy, finished, func(conn *net.TCPConn) {
			tcp++
			if err := serveTorFeedSOCKS(conn, w.name, 443, w.backendPort, w.backendPort == 0, &connects); err != nil {
				serveErr = err
			}
		})
		done <- errors.Join(err, serveErr)
	}()
	ctx, cancel := context.WithTimeout(t.Context(), 10*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, w.binary, args...)
	var stdout, stderr bytes.Buffer
	cmd.Stdout, cmd.Stderr = &stdout, &stderr
	runErr := cmd.Run()
	close(finished)
	if err := <-done; err != nil {
		t.Fatalf("SOCKS observation: %v", err)
	}
	var exit *exec.ExitError
	if ctx.Err() != nil || runErr != nil && !errors.As(runErr, &exit) {
		t.Fatalf("worker process: %v (context %v)", runErr, ctx.Err())
	}
	return torWorkerRun{PID: cmd.Process.Pid, Exit: cmd.ProcessState.ExitCode(), Stdout: stdout.String(),
		Stderr: stderr.String(), TCP: tcp, SOCKSConnect: int(connects.Load())}
}

// torJobPublication keeps the two signed revisions and one public receiver enrollment.
// Only public material enters worker profiles.
type torJobPublication struct {
	verifier *consumerFixture
	initial  current.Head
	minimum  current.Floor
	trust    public.Config
	source   *truststatefile.File
	active   []byte
	pin      current.DeliveryPin
}

func issueTorJobPublication(t *testing.T, db torTestFloor) torJobPublication {
	t.Helper()
	var issued time.Time
	if err := db.admin.QueryRow(t.Context(), "SELECT clock_timestamp()").Scan(&issued); err != nil {
		t.Fatal(err)
	}
	issued = issued.UTC()
	v, initial, _, _, _, receiver := currentConsumer(t, podFixtureInput{profile: plan.TorExitTLS, at: issued.Add(-time.Second)})
	dir := t.TempDir()
	trust := publicConsumerConfig(t, v, func(name string, data []byte) string {
		return pgFixtureWrite(t, filepath.Join(dir, name), data)
	})
	trust.Trust.AsOf = time.Time{}
	source, active, pin := publishTimelineDeny(t, v, issued, issued)
	return torJobPublication{verifier: v, initial: initial.head, minimum: receiver.Floor, trust: trust, source: source, active: active, pin: pin}
}

func (p torJobPublication) enqueue(t *testing.T, db torTestFloor, cfg *follow.FollowConfig) (id, checkpoint string) {
	t.Helper()
	c := &cfg.Fetch.Consumer
	c.Floor, c.Verification = p.minimum, p.trust
	c.CheckpointDirectory = provisionDeliveryHead(t, p.initial)
	checkpoint = filepath.Join(c.CheckpointDirectory, "head.json")
	head := pgFixtureRead(t, checkpoint)
	if outcomecrypto.Digest(head) != c.Floor.Digest {
		t.Fatal("receiver checkpoint differs from its enrollment")
	}
	db.enroll(t, *cfg, head)
	_, _, closeReceiver, err := consumer.OpenConfig(t.Context(), *c, "adopt")
	if err != nil {
		t.Fatalf("open registered receiver before queuing the job: %v", err)
	}
	closeReceiver()
	return db.enqueue(t, p.pin), checkpoint
}

// TestTorWorkerPostgresBeforeClaim runs status and run-next as distinct native
// processes. It compares the same live job, SQL executions, committed rows and
// checkpoint on either side of the route validation boundary.
func TestTorWorkerPostgresBeforeClaim(t *testing.T) {
	worker, cfg, _ := newTorPostgresWorker(t)
	db := startTorTestFloor(t, &cfg)
	p := issueTorJobPublication(t, db)
	id, checkpoint := p.enqueue(t, db, &cfg)
	pin, c := p.pin, cfg.Fetch.Consumer
	dir := t.TempDir()
	validPath, emptyPath := filepath.Join(dir, "valid.json"), filepath.Join(dir, "empty.json")
	writeGeneratedJSON(t, validPath, cfg)
	empty := cfg
	empty.Fetch.Feed.Tor.SOCKSAddress = ""
	empty.Fetch.Feed.Tor.RouteDigest = torFeedRouteDigest(empty.Fetch.Feed.Tor.Endpoint, "")
	writeGeneratedJSON(t, emptyPath, empty)

	before := db.snapshot(t, id, checkpoint)
	if before.JobID != id || before.Revision != pin.Revision || before.State != "queued" || before.Claims != 0 ||
		before.Reports != 0 || before.HistoryRows != 1 || before.FloorSequence != c.Floor.Sequence ||
		before.FloorDigest != c.Floor.Digest || before.LocalDigest != c.Floor.Digest {
		t.Fatalf("unexpected initial enrollment: %+v", before)
	}
	mark := pgFixtureRead(t, db.log)
	status := worker.run(t, "status", validPath, current.Outcome)
	var row job.Status
	window, audit := db.auditWindow(t, mark)
	if status.Exit != 0 || json.Unmarshal([]byte(status.Stdout), &row) != nil || !row.Valid() || !row.Pin.Equal(pin) ||
		row.State != "queued" || status.TCP != 0 || countTorSQL(audit, "read_delivery_job") != 1 {
		t.Fatalf("could not observe the enrolled job and its authenticated status read: %+v audit=%v", status, audit)
	}
	logTorRecord(t, "status_probe", map[string]any{"job_id": id, "status": row, "client": status,
		"log_offset": len(mark), "postgres_log": window, "statements": audit})
	for _, phase := range []struct {
		name, path, state                             string
		reads, claims, reports, connects, totalClaims int
	}{
		{"empty_socks", emptyPath, "queued", 0, 0, 0, 0, 0},
		{"registered_socks", validPath, "attention_required", 1, 1, 1, 1, 1},
		{"repeat_after_attention", validPath, "attention_required", 1, 0, 0, 0, 1},
	} {
		config, err := follow.ReadFollowStatusConfig(phase.path)
		if err != nil {
			t.Fatalf("%s: invalid enrollment: %v", phase.name, err)
		}
		route := config.Fetch.Feed.Tor
		mark := pgFixtureRead(t, db.log)
		client := worker.run(t, "run-next", phase.path, current.Outcome)
		window, statements := db.auditWindow(t, mark)
		after := db.snapshot(t, id, checkpoint)
		reads := countTorSQL(statements, "read_delivery_job")
		claims := countTorSQL(statements, "claim_delivery_job")
		reports := countTorSQL(statements, "report_delivery_job")
		observation := map[string]any{"case": phase.name, "before": before, "after": after, "client": client,
			"endpoint": route.Endpoint, "socks_address": route.SOCKSAddress, "route_digest": route.RouteDigest,
			"log_offset": len(mark), "postgres_log": window,
			"statements": statements, "sql_reads": reads, "sql_claims": claims, "sql_reports": reports}
		logTorRecord(t, "observation", observation)
		if after.JobID != before.JobID || after.Revision != before.Revision || after.FloorDigest != before.FloorDigest ||
			after.LocalDigest != before.LocalDigest || after.FloorSequence != before.FloorSequence || after.HistoryRows != before.HistoryRows {
			t.Fatalf("%s: job identity or receiver changed", phase.name)
		}
		if claims != phase.claims || after.Claims != phase.totalClaims {
			t.Fatalf("%s: claim SQL executions=%d, committed claims=%d; want %d, %d", phase.name, claims, after.Claims, phase.claims, phase.totalClaims)
		}
		if reads != phase.reads || reports != phase.reports || after.State != phase.state || after.Reports != phase.totalClaims ||
			client.TCP != phase.connects || client.SOCKSConnect != phase.connects || client.Exit != 1 ||
			client.Stdout != "" || !strings.Contains(client.Stderr, job.ErrJob.Error()) ||
			(phase.claims == 0 && after != before) || (phase.reads == 0 && len(statements) != 0) {
			t.Fatalf("%s: unexpected worker, database or proxy observation", phase.name)
		}
		before = after
	}
}

func logTorRecord(t *testing.T, label string, record any) {
	t.Helper()
	raw, err := json.Marshal(record)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("%s %s", label, raw)
}

func countTorSQL(statements []string, function string) int {
	count := 0
	for _, line := range statements {
		if strings.Contains(line, "floor_api."+function+"(") {
			count++
		}
	}
	return count
}
