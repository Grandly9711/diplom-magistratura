//go:build linux && floorpostgres

package podobservation_test

import (
	"bytes"
	"context"
	"fmt"
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"

	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	consumer "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
)

// torTestFloor owns a fresh PostgreSQL primary. The test operator observes
// the tables over a private Unix socket. The worker's profile names the
// loopback TLS endpoint and its enrolled certificate.
type torTestFloor struct {
	admin     *pgx.Conn
	data, log string
}

func pgFixtureWrite(t *testing.T, path string, data []byte) string {
	t.Helper()
	if err := os.WriteFile(path, data, 0600); err != nil {
		t.Fatal(err)
	}
	return path
}

func pgFixtureRead(t *testing.T, path string) []byte {
	t.Helper()
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	return data
}

func startTorTestFloor(t *testing.T, cfg *cycle.FollowConfig) torTestFloor {
	t.Helper()
	db := startTorTestPrimary(t, &cfg.Fetch.Consumer.FloorAuthority.Database)
	for _, migration := range []string{"001_independent_floor.sql", "002_incarnation_cutover.sql", "003_v2_delivery_jobs.sql", "004_v2_delivery_dispatch.sql"} {
		db.migrate(t, "checkpointfloor", migration)
	}
	return db
}

// startTorTestPrimary creates a separate loopback primary and CA for each
// authority. Only the operator uses its Unix socket. A second test certificate
// can authenticate the floor recovery login after the operator enrolls it.
func startTorTestPrimary(t *testing.T, db *consumer.Connection) torTestFloor {
	t.Helper()
	dir := t.TempDir()
	data, log := filepath.Join(dir, "pgdata"), filepath.Join(dir, "postgres.log")
	run := func(args ...string) {
		t.Helper()
		cmd := exec.CommandContext(t.Context(), args[0], args[1:]...)
		if out, err := cmd.CombinedOutput(); err != nil {
			diagnostic, _ := os.ReadFile(log)
			t.Fatalf("%s: %v: %s\n%s", args[0], err, out, diagnostic)
		}
	}
	run("initdb", "-D", data, "-U", "fixture_owner", "--no-locale", "--encoding=UTF8", "--auth-local=trust", "--auth-host=reject")
	front, err := net.ListenTCP("tcp4", &net.TCPAddr{IP: net.IPv4(127, 0, 0, 1)})
	if err != nil {
		t.Fatal(err)
	}
	port := front.Addr().(*net.TCPAddr).Port
	if err := front.Close(); err != nil {
		t.Fatal(err)
	}
	db.Address, db.Port, db.Name, db.User = "127.0.0.1", uint16(port), "postgres", "reader"
	pki := truststatefixture.NewIndependentPKI(t, db.TLS.ServerName)
	db.TLS = pki.Client
	// Use PostgreSQL's own quoting rules for paths supplied through TMPDIR.
	quote := func(s string) string { return "'" + strings.NewReplacer("\\", "\\\\", "'", "''").Replace(s) + "'" }
	pgFixtureWrite(t, filepath.Join(data, "postgresql.auto.conf"), []byte(fmt.Sprintf(
		"listen_addresses='127.0.0.1'\nport=%d\nunix_socket_directories=%s\nssl=on\nssl_min_protocol_version='TLSv1.3'\n"+
			"ssl_ca_file=%s\nssl_cert_file=%s\nssl_key_file=%s\nlog_line_prefix='%%m [%%p] %%u@%%d/%%a '\nlog_parameter_max_length=0\n",
		port, quote(dir), quote(pki.Server.CAFile), quote(pki.Server.CertificateFile), quote(pki.Server.KeyFile))))
	pgFixtureWrite(t, filepath.Join(data, "pg_hba.conf"), []byte("local all fixture_owner trust\nhostssl postgres reader 127.0.0.1/32 cert\nhostssl postgres checkpoint_recovery 127.0.0.1/32 cert map=restore\n"))
	pgFixtureWrite(t, filepath.Join(data, "pg_ident.conf"), []byte("restore intruder checkpoint_recovery\n"))
	t.Cleanup(func() {
		if _, err := os.Stat(filepath.Join(data, "postmaster.pid")); os.IsNotExist(err) {
			return
		}
		// testing cancels t.Context before cleanup. Give shutdown its own budget.
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		if out, err := exec.CommandContext(ctx, "pg_ctl", "-D", data, "-w", "-t", "8", "-m", "fast", "stop").CombinedOutput(); err != nil {
			t.Errorf("stop private PostgreSQL: %v: %s", err, out)
		}
	})
	run("pg_ctl", "-D", data, "-l", log, "-w", "-t", "15", "start")
	options, err := pgx.ParseConfig("user=fixture_owner dbname=postgres sslmode=disable")
	if err != nil {
		t.Fatal(err)
	}
	options.Host, options.Port = dir, uint16(port)
	admin, err := pgx.ConnectConfig(t.Context(), options)
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() { _ = admin.Close(context.Background()) })
	var version string
	if err := admin.QueryRow(t.Context(), "SHOW server_version").Scan(&version); err != nil {
		t.Fatal(err)
	}
	t.Logf("PostgreSQL %s, TLS peer %s, login %s", version, net.JoinHostPort(db.Address, strconv.Itoa(port)), db.User)
	return torTestFloor{admin: admin, data: data, log: log}
}

func (db torTestFloor) migrate(t *testing.T, component, migration string) {
	t.Helper()
	sql := pgFixtureRead(t, filepath.Join("..", "..", "sql", component, migration))
	if _, err := db.admin.Exec(t.Context(), string(sql)); err != nil {
		t.Fatalf("%s/%s: %v", component, migration, err)
	}
}

func (db torTestFloor) enroll(t *testing.T, cfg cycle.FollowConfig, head []byte) {
	t.Helper()
	c := cfg.Fetch.Consumer
	sql := pgFixtureRead(t, filepath.Join("testdata", "tor_worker_floor.sql"))
	if _, err := db.admin.Exec(t.Context(), string(sql), pgx.QueryExecModeSimpleProtocol, c.FloorAuthority.ServiceID,
		c.FloorAuthority.IncarnationID, c.Floor.CheckpointID, c.Floor.EnrollmentID, head, cfg.SnapshotID(current.Outcome)); err != nil {
		t.Fatal(err)
	}
}

func (db torTestFloor) enqueue(t *testing.T, pin current.DeliveryPin) string {
	t.Helper()
	const sql = `INSERT INTO floor_core.delivery_jobs (service_id,incarnation_id,checkpoint_id,enrollment_id,purpose,
		    revision,epoch,deny_status,envelope_digest,issued_at,not_after)
		SELECT service_id,incarnation_id,checkpoint_id,enrollment_id,purpose,$2,$3,$4,$5,$6,$7
		FROM floor_core.delivery_streams WHERE snapshot_id=$1::uuid RETURNING job_id::text`
	var id string
	if err := db.admin.QueryRow(t.Context(), sql, pin.SnapshotID, pin.Revision, pin.Epoch, pin.Status, pin.EnvelopeDigest, pin.IssuedAt, pin.NotAfter).Scan(&id); err != nil {
		t.Fatal(err)
	}
	return id
}

// Snapshot fields come from committed floor rows and the separately read
// checkpoint file. A status label alone cannot show a rolled-back claim.
type torQueueSnapshot struct {
	JobID, State, FloorDigest, LocalDigest string
	Revision, FloorSequence, HistoryRows   int64
	Claims, Reports                        int
}

func (db torTestFloor) snapshot(t *testing.T, id, checkpoint string) torQueueSnapshot {
	t.Helper()
	const sql = `SELECT j.job_id::text,j.revision,
		floor_core.delivery_status(j.service_id,j.incarnation_id,j.checkpoint_id,j.enrollment_id,j.purpose,j.revision)->>'State',
		h.sequence,h.digest,(SELECT count(*) FROM floor_core.history WHERE checkpoint_id=j.checkpoint_id),
		(SELECT count(*) FROM floor_core.delivery_claims WHERE job_id=j.job_id),
		(SELECT count(*) FROM floor_core.delivery_reports WHERE job_id=j.job_id)
		FROM floor_core.delivery_jobs j JOIN floor_core.heads f USING(service_id,incarnation_id,checkpoint_id,enrollment_id)
		JOIN floor_core.history h USING(service_id,incarnation_id,checkpoint_id,enrollment_id,sequence) WHERE j.job_id=$1::uuid`
	var s torQueueSnapshot
	if err := db.admin.QueryRow(t.Context(), sql, id).Scan(&s.JobID, &s.Revision, &s.State, &s.FloorSequence, &s.FloorDigest, &s.HistoryRows, &s.Claims, &s.Reports); err != nil {
		t.Fatal(err)
	}
	s.LocalDigest = outcomecrypto.Digest(pgFixtureRead(t, checkpoint))
	return s
}

// Each cut spans exactly one CLI process. log_statement records executions
// before the result or commit. Bind parameter values (including tokens) are disabled.
func (db torTestFloor) auditWindow(t *testing.T, previous []byte) (string, []string) {
	t.Helper()
	return db.auditLogin(t, previous, "reader")
}

func (db torTestFloor) auditLogin(t *testing.T, previous []byte, login string) (string, []string) {
	t.Helper()
	raw := pgFixtureRead(t, db.log)
	if !bytes.HasPrefix(raw, previous) || !bytes.HasSuffix(raw, []byte{'\n'}) {
		t.Fatal("PostgreSQL log rotated or ended inside a record")
	}
	window := string(raw[len(previous):])
	statements := []string{}
	for _, line := range strings.Split(window, "\n") {
		// Attribute activity to the authenticated login, even if a client
		// changes its application_name. An error's STATEMENT is not a second execution.
		_, tail, found := strings.Cut(line, "] "+login+"@postgres/")
		_, message, logged := strings.Cut(tail, " LOG:  ")
		if found && logged && (strings.HasPrefix(message, "statement: ") || strings.HasPrefix(message, "execute ")) {
			statements = append(statements, line)
		}
	}
	return window, statements
}
