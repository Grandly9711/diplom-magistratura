//go:build linux && floorpostgres

package podobservation_test

import (
	"bytes"
	"context"
	"errors"
	"net"
	"os/exec"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"

	policy "pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
)

// observeStoppedPolicy independently checks the postmaster and its numeric
// endpoint. A refused dial is the operator's probe, outside the CLI window.
func (db torTestFloor) observeStoppedPolicy(t *testing.T, peer string) {
	t.Helper()
	status, err := exec.CommandContext(t.Context(), "pg_ctl", "-D", db.data, "status").CombinedOutput()
	var exited *exec.ExitError
	if !errors.As(err, &exited) || exited.ExitCode() != 3 || !strings.Contains(string(status), "no server running") {
		t.Fatalf("policy postmaster was not stopped: %s (%v)", status, err)
	}
	ctx, cancel := context.WithTimeout(t.Context(), time.Second)
	defer cancel()
	conn, err := (&net.Dialer{}).DialContext(ctx, "tcp4", peer)
	if conn != nil {
		_ = conn.Close()
	}
	if !errors.Is(err, syscall.ECONNREFUSED) {
		t.Fatalf("expected connection refused at the policy endpoint %s, got %v", peer, err)
	}
	logTorRecord(t, "policy_probe", map[string]any{"at": time.Now().UTC(), "endpoint": peer,
		"pg_ctl_exit": exited.ExitCode(), "pg_ctl_output": strings.TrimSpace(string(status)), "dial_error": err.Error()})
}

// whilePolicyStopped brackets the sampled commands with two observations of
// an actual outage. Start reuses the same data directory and enrolled TLS keys.
func (db *torTestFloor) whilePolicyStopped(t *testing.T, sample func()) {
	t.Helper()
	before := db.postmaster(t)
	config := db.admin.Config()
	peer := net.JoinHostPort("127.0.0.1", strconv.Itoa(int(config.Port)))
	if err := db.admin.Close(t.Context()); err != nil {
		t.Fatal(err)
	}
	control := func(action string) {
		t.Helper()
		cmd := exec.CommandContext(t.Context(), "pg_ctl", "-D", db.data, "-l", db.log, "-w", "-t", "8", "-m", "fast", action)
		if out, err := cmd.CombinedOutput(); err != nil {
			t.Fatalf("%s private policy primary: %v: %s", action, err, out)
		}
	}
	control("stop")
	db.observeStoppedPolicy(t, peer)
	sample()
	db.observeStoppedPolicy(t, peer)
	control("start")
	db.reconnect(t, config)
	after := db.postmaster(t)
	checkPostmasterRestart(t, before, after)
	logTorRecord(t, "policy_restart", map[string]any{"before": before, "after": after, "endpoint": peer})
}

// TestTorWorkerPostgresPolicyOutage gives two receivers the same fresh
// report. Verification must stop while their shared policy source is down.
// Only one receiver adopts the signed revocation during that outage.
func TestTorWorkerPostgresPolicyOutage(t *testing.T) {
	pair := newCheckpointPair(t)
	p := pair.publication
	baseline := pair.verify(t, pair.main, "enrolled_main")
	validUntil := baseline.trusted(t, p, 1)
	control := pair.verify(t, pair.control, "enrolled_control")
	if !control.trusted(t, p, 1).Equal(validUntil) {
		t.Fatal("the two enrolled receivers must start inside the same report validity window")
	}
	active := pgFixtureRead(t, pair.control.file)
	var delivered checkpointRun
	var retained []byte
	pair.main.head.whilePolicyStopped(t, func() {
		for _, arm := range []struct {
			trial    checkpointTrial
			previous torQueueSnapshot
			phase    string
		}{{pair.main, baseline.After, "policy_down_main"}, {pair.control, control.After, "policy_down_control"}} {
			refusal := pair.verify(t, arm.trial, arm.phase)
			refusal.refused(t, validUntil, policy.ErrSource, checkpointCalls{})
			if refusal.Before != arm.previous {
				t.Fatalf("%s did not begin with the original active receiver", arm.phase)
			}
		}
		delivered, retained = pair.deliver(t)
		refusal := pair.verify(t, pair.main, "policy_down_after_delivery")
		refusal.refused(t, validUntil, policy.ErrSource, checkpointCalls{})
		if delivered.Before != baseline.After || refusal.Before != delivered.After {
			t.Fatal("delivery during the outage did not account for the complete receiver transition")
		}
	})
	mainFile, pendingFile := pgFixtureRead(t, pair.main.file), pgFixtureRead(t, pair.control.file)
	mainHead := pair.main.floor.retainedBytes(t, delivered.After)
	pendingHead := pair.control.floor.retainedBytes(t, control.After)
	if !bytes.Equal(mainFile, retained) || !bytes.Equal(mainHead, retained) ||
		!bytes.Equal(pendingFile, active) || !bytes.Equal(pendingHead, active) {
		t.Fatal("receivers lost the adopted denial or the pending active copy across the policy outage")
	}
	logTorRecord(t, "policy_checkpoints", map[string]any{"main_db": mainHead, "main_file": mainFile,
		"control_db": pendingHead, "control_file": pendingFile})
	mainResult := pair.verify(t, pair.main, "delivered_after_policy_restore")
	mainResult.refused(t, validUntil, current.ErrCurrent, checkpointCalls{FloorReads: 1})
	controlResult := pair.verify(t, pair.control, "pending_after_policy_restore")
	if !controlResult.trusted(t, p, 2).Equal(validUntil) || mainResult.Before != delivered.After || controlResult.Before != control.After {
		t.Fatal("the two decisions after policy recovery must reflect which receiver obtained the signed revocation")
	}
}
