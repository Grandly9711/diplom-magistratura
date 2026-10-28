package uncertaintyflowpg

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"reflect"
	"testing"
	"time"

	"pipeline-tool/internal/adapters/postgresql/attemptreader"
	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	"pipeline-tool/internal/adapters/postgresql/uncertaintyport"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/uncertainty"
	"pipeline-tool/internal/aprime/effect"
)

// observedReader changes only the interleaving after the real read has finished.
// It does not forge a snapshot, authentication or SQL result. The hook is an
// operator transaction committed before the application's conditional write.
type observedReader struct {
	inner app.AttemptReader
	reads int
	after func()
}

func (r *observedReader) LoadAttempt(ctx context.Context, k app.AttemptKey) (app.AttemptSnapshot, error) {
	r.reads++
	s, err := r.inner.LoadAttempt(ctx, k)
	if err == nil && r.after != nil {
		r.after()
	}
	return s, err
}

var cases = []string{"Create", "Update", "ForeignDomain", "Closed", "Cancelled", "Superseded", "NoWriteACL", "StaleCAS", "Expired", "ReplacedClaim", "NewClaim", "BeforeCommitError", "AfterCommitError", "CancelAfterCommit", "DeferredCommitError", "WrongParent", "Retired", "ReadDenied", "ReadAfterReplacedClaim", "ReadCancelled"}

// TestUncertaintyServicePostgreSQL wires the real read adapter, consumer service
// and write bridge. Its independent operator compares every fixture table and
// recovery uses a fresh read-only LOGIN/context. This is not a deployed worker.
func TestUncertaintyServicePostgreSQL(t *testing.T) {
	if os.Getenv("APRIME_UNCERTAINTY_DISPOSABLE") != "true" || os.Getenv("APRIME_UNCERTAINTY_TOKEN") == "" {
		t.Fatal("runner-owned disposable marker required; no SKIP")
	}
	root, err := open("postgres", "postgres", nil)
	must(t, err)
	defer root.Close()
	var token string
	must(t, root.QueryRow("SELECT token FROM public.aprime_uncertainty_stand").Scan(&token))
	if token != os.Getenv("APRIME_UNCERTAINTY_TOKEN") {
		t.Fatal("disposable marker mismatch")
	}
	data, err := os.ReadFile("/tmp/uncertainty-fixtures/descriptors.json")
	must(t, err)
	var ds []descriptor
	must(t, json.Unmarshal(data, &ds))
	anchors := map[string]descriptor{}
	for _, d := range ds {
		anchors[d.Name] = d
	}
	for n, name := range cases {
		t.Run(name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
			defer cancel()
			database := fmt.Sprintf("a_prime_test_uncertainty_flow_%d", n)
			_, err := root.ExecContext(ctx, "CREATE DATABASE "+database+" TEMPLATE a_prime_test_uncertainty_go_template")
			must(t, err)
			admin, err := open(database, "postgres", nil)
			must(t, err)
			defer admin.Close()
			d, role, readRole := anchors["create"], "uncertain_main", "uncertain_read_main"
			if name == "Update" {
				d, role, readRole = anchors["update"], "uncertain_update", "uncertain_read_update"
			}
			if name == "ForeignDomain" {
				d, role, readRole = anchors["foreign"], "uncertain_foreign", "uncertain_read_foreign"
			}
			if name == "NoWriteACL" {
				role = "uncertain_no_write"
			}
			if name == "ReadDenied" {
				readRole = "uncertain_read_foreign"
			}
			setup := map[string]string{
				"Closed":                 "UPDATE read_core.gates SET stage='closed',version=version+1",
				"Cancelled":              "UPDATE read_core.operations SET state='cancelled',cancel_requested=true",
				"Superseded":             "UPDATE read_core.operations SET state='superseded',superseded=true",
				"Expired":                "UPDATE read_core.coordination_scopes SET lease_expires_at=clock_timestamp()-interval '1 second'",
				"NewClaim":               "UPDATE read_core.coordination_scopes SET holder_worker_id='recovery-worker',epoch=epoch+1",
				"ReadAfterReplacedClaim": "UPDATE read_core.coordination_scopes SET epoch=epoch+1",
				"Retired":                "UPDATE read_core.physical_clusters SET state='retired'",
			}
			if sql := setup[name]; sql != "" {
				_, err = admin.ExecContext(ctx, sql)
				must(t, err)
			}
			if name == "NewClaim" {
				d.Key.WorkerID, d.Key.Epoch = "recovery-worker", 8
				role, readRole = "uncertain_recovery", "uncertain_read_recovery"
			}
			f := &fault{cancel: cancel}
			f.mode = map[string]string{"BeforeCommitError": "before", "AfterCommitError": "after", "CancelAfterCommit": "cancel_after", "DeferredCommitError": "profile_off"}[name]
			pool, err := open(database, role, f)
			must(t, err)
			defer pool.Close()
			pool.SetMaxOpenConns(1)
			rp, err := open(database, readRole, nil)
			must(t, err)
			defer rp.Close()
			r, err := attemptreader.New(rp, d.Key.Store)
			must(t, err)
			reads := &observedReader{inner: r}
			w, err := uncertaintyport.New(pool, d.Key.Store)
			must(t, err)
			s, err := uncertainty.New(reads, w, d.Key.Store)
			must(t, err)
			in := uncertainty.Request{Key: d.Key, Gate: d.Gate, AttemptID: d.AttemptID}
			if name == "WrongParent" {
				in.Gate = anchors["isolated"].Gate
			}
			before := inventory(t, admin)
			if name == "StaleCAS" || name == "ReplacedClaim" {
				reads.after = func() {
					query := "UPDATE read_core.operations SET version=version+1"
					if name == "ReplacedClaim" {
						query = "UPDATE read_core.coordination_scopes SET epoch=epoch+1"
					}
					_, err := admin.ExecContext(ctx, query)
					must(t, err)
					// Exclude exactly the operator's concurrent change from the write delta.
					before = inventory(t, admin)
				}
			}
			if name == "ReadCancelled" {
				reads.after = cancel
			}
			var lower time.Time
			must(t, admin.QueryRowContext(ctx, "SELECT clock_timestamp()").Scan(&lower))
			result, callErr := s.Record(ctx, in)
			persisted, sqlstate, writeCalls, commits := true, "", 1, 1
			var cause error
			switch name {
			case "NoWriteACL", "WrongParent":
				persisted, sqlstate, commits = false, "PWC02", 0
			case "Expired", "Retired", "StaleCAS", "ReplacedClaim":
				persisted, sqlstate, commits = false, "PDU02", 0
			case "ReadDenied", "ReadAfterReplacedClaim":
				persisted, sqlstate, writeCalls, commits = false, "PRA03", 0, 0
			case "ReadCancelled":
				persisted, cause, writeCalls, commits = false, context.Canceled, 0, 0
			case "BeforeCommitError":
				persisted, cause = false, injected
			case "AfterCommitError":
				cause = injected
			case "CancelAfterCommit":
				cause = context.Canceled
			case "DeferredCommitError":
				persisted, sqlstate = false, "PIA04"
			}
			if sqlstate != "" {
				if state(callErr) != sqlstate {
					t.Fatalf("wrong SQL refusal: want %s got %v", sqlstate, callErr)
				}
			} else if cause != nil {
				if !errors.Is(callErr, cause) {
					t.Fatalf("lost completion failure: %v", callErr)
				}
			} else if callErr != nil {
				t.Fatalf("valid service write failed: %v", callErr)
			}
			if errors.Is(callErr, uncertainty.ErrWriteUnconfirmed) != (callErr != nil && writeCalls == 1) {
				t.Fatalf("wrong service classification: %v", callErr)
			}
			if callErr != nil && !reflect.DeepEqual(result, effect.Effect{}) {
				t.Fatal("error exposed a usable result")
			}
			if reads.reads != 1 {
				t.Fatal("service retried or recovered internally")
			}
			f.Lock()
			if f.writes != writeCalls || f.begins != writeCalls || f.commits != commits {
				t.Fatalf("unexpected write/transaction count: %+v", f)
			}
			if writeCalls == 1 && !reflect.DeepEqual(f.profile, []string{"on", "read committed", "off", "4s", "10s", role}) {
				t.Fatal("wrong actual SQL writer profile")
			}
			f.Unlock()
			readCtx, readCancel := context.WithTimeout(context.Background(), 3*time.Second)
			defer readCancel()
			// Recovery uses separately authorized credentials and a fresh context.
			if name == "ReadDenied" {
				rp2, e := open(database, "uncertain_read_main", nil)
				must(t, e)
				defer rp2.Close()
				r, err = attemptreader.New(rp2, d.Key.Store)
				must(t, err)
			}
			if name == "ReplacedClaim" || name == "ReadAfterReplacedClaim" {
				d.Key.Epoch++
			}
			q, err := app.NewAttemptQueryService(r, d.Key.Store)
			must(t, err)
			got, err := q.ReadAttempt(readCtx, d.Key, d.AttemptID)
			must(t, err)
			path := d.Name + "-executing.json"
			if persisted {
				path = d.Name + "-uncertain.json"
			}
			data, err := os.ReadFile(filepath.Join("/tmp/uncertainty-fixtures", path))
			must(t, err)
			want, err := finalizationcodec.Decode(data)
			must(t, err)
			want.Work.Key = d.Key
			if name == "Cancelled" {
				want.Work.Operation.State, want.Work.Operation.CancelRequested = app.OperationCancelled, true
			}
			if name == "Superseded" {
				want.Work.Operation.State, want.Work.Operation.Superseded = app.OperationSuperseded, true
			}
			if name == "StaleCAS" {
				want.Work.Operation.Version++
			}
			if got.Presence != app.AttemptRecorded || !reflect.DeepEqual(got.Snapshot, want.Work) || !reflect.DeepEqual(got.Attempt, want.Work.Effect.Attempts()[0]) {
				t.Fatal("separate read differs from expected typed transition")
			}
			if callErr == nil && !reflect.DeepEqual(result, want.Work.Effect) {
				t.Fatal("successful return differs from committed projection")
			}
			if _, e := got.Snapshot.Effect.BeginAttempt("blind-retry"); !errors.Is(e, effect.ErrRetry) || got.Attempt.State.Terminal() || got.Attempt.Dispatch != effect.MayHaveBeenSent {
				t.Fatal("unknown outcome acquired retry or lost dispatch")
			}
			after := inventory(t, admin)
			if persisted {
				checkFootprint(t, admin, before, after, d, role, lower)
			} else if !reflect.DeepEqual(before, after) {
				t.Fatal("refusal changed persisted rows")
			}
			if persisted && name != "ReadDenied" {
				reads.after = nil
				_, e := s.Record(readCtx, in)
				if !errors.Is(e, uncertainty.ErrUnsupported) || errors.Is(e, uncertainty.ErrWriteUnconfirmed) {
					t.Fatalf("already recorded uncertainty accepted: %v", e)
				}
				f.Lock()
				repeated := f.writes
				f.Unlock()
				if repeated != writeCalls || !reflect.DeepEqual(after, inventory(t, admin)) {
					t.Fatal("explicit repeat wrote again")
				}
			}
			// Single-connection pool must be usable after every failure boundary.
			must(t, pool.PingContext(readCtx))
		})
	}
}

func TestInvalidBridgeConfiguration(t *testing.T) {
	if a, err := uncertaintyport.New(nil, app.StoreIdentity{}); a != nil || !errors.Is(err, app.ErrConfiguration) {
		t.Fatal("nil pool accepted")
	}
	for _, a := range []*uncertaintyport.Adapter{nil, {}} {
		if err := a.RecordDispatchUncertainty(context.Background(), uncertainty.Commit{}); !errors.Is(err, app.ErrConfiguration) {
			t.Fatal("zero bridge accepted")
		}
	}
}
