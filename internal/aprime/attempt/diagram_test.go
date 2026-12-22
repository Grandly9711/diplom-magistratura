package attempt_test

import (
	"bufio"
	"errors"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"testing"

	"pipeline-tool/internal/aprime/attempt"
)

// This contract oracle reads the canonical diagram independently of the
// implementation transition table. A changed
// verdict or an added dispatch edge must fail even if both are terminal.
const diagramPath = "../../../handoff/diagrams/09-effect-attempt-state.mmd"

var diagramStates = map[string]attempt.State{
	"Proposed": attempt.Proposed, "Reserved": attempt.Reserved,
	"Executing": attempt.Executing, "Verifying": attempt.Verifying,
	"Indeterminate": attempt.Indeterminate, "Reconciling": attempt.Reconciling,
	"Succeeded": attempt.Succeeded, "FailedNoEffect": attempt.FailedNoEffect,
	"ReconciledAbsent": attempt.ReconciledAbsent, "Denied": attempt.Denied,
	"NoOp": attempt.NoOp, "Cancelled": attempt.Cancelled,
	"AttentionRequired": attempt.AttentionRequired,
}

var diagramLabels = map[string]attempt.Event{
	"GuardDeny": attempt.GuardDeny, "GuardNoOp": attempt.GuardNoOp,
	"GuardAllow": attempt.GuardAllow, "CancelBeforeDispatch": attempt.CancelBeforeDispatch,
	"Dispatch": attempt.DispatchCommitted, "DefinitiveResponse": attempt.ResponseReceived,
	"DefinitiveRejection": attempt.NoEffectProven, "Timeout": attempt.DispatchUncertain,
	"Disconnect": attempt.DispatchUncertain, "CrashAfterDispatch": attempt.DispatchUncertain,
	"EvidenceMatches": attempt.EffectObserved, "ProtocolNoEffectProof": attempt.NoEffectProven,
	"CurrentAbsenceObserved": attempt.CurrentAbsenceObserved,
	"EvidenceStale":          attempt.EvidenceUnavailable, "EvidenceUnavailable": attempt.EvidenceUnavailable,
	"FreshReadPossible": attempt.ReconciliationStarted, "Observe or Wait": attempt.ObserveOrWait,
	"EffectProven": attempt.EffectObserved, "AuthoritativeNoEffectProof": attempt.NoEffectProven,
	"StillUnknown": attempt.StillUnknown, "IdentityMismatch": attempt.EscalateReconciliation,
	"ForeignOwner": attempt.EscalateReconciliation, "UIDConflict": attempt.EscalateReconciliation,
	"ClockUncertain": attempt.EscalateReconciliation, "DeadlineExceeded": attempt.EscalateReconciliation,
}

// oracleEdge identifies a state and incoming event in the independent transition table.
// The conformance check compares the state machine's answer for that pair with the
// documented lifecycle.
type oracleEdge struct {
	from  attempt.State
	event attempt.Event
}

var arrow = regexp.MustCompile(`^(\[\*\]|[A-Za-z]+)\s*-->\s*(\[\*\]|[A-Za-z]+)\s*(?::\s*(.+))?$`)

func TestTransitionsMatchCanonicalDiagram(t *testing.T) {
	f, err := os.Open(filepath.FromSlash(diagramPath))
	if err != nil {
		t.Fatalf("open canonical FSM: %v", err)
	}
	defer f.Close()
	edges := map[oracleEdge]attempt.State{}
	terminal := map[attempt.State]bool{}
	var initial attempt.State
	state := func(name string) attempt.State {
		s, ok := diagramStates[name]
		if !ok {
			t.Fatalf("unknown diagram state %q", name)
		}
		return s
	}
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		m := arrow.FindStringSubmatch(strings.TrimSpace(sc.Text()))
		switch {
		case m == nil:
		case m[1] == "[*]":
			initial = state(m[2])
		case m[2] == "[*]":
			terminal[state(m[1])] = true
		default:
			label, _, _ := strings.Cut(m[3], "[")
			label, _, _ = strings.Cut(label, "/")
			for _, alt := range strings.Split(label, "|") {
				ev, ok := diagramLabels[strings.TrimSpace(alt)]
				if !ok {
					t.Fatalf("diagram label %q has no event", strings.TrimSpace(alt))
				}
				edges[oracleEdge{state(m[1]), ev}] = state(m[2])
			}
		}
	}
	if err := sc.Err(); err != nil {
		t.Fatalf("read canonical FSM: %v", err)
	}
	if initial != attempt.Proposed || len(edges) != 20 {
		t.Fatalf("parsed initial %q and %d edges; want proposed and 20", initial, len(edges))
	}
	for _, s := range diagramStates {
		if s.Terminal() != terminal[s] {
			t.Errorf("%s: Terminal()=%v, diagram %v", s, s.Terminal(), terminal[s])
		}
		for _, ev := range lifecycleEvents {
			got, err := attempt.Transition(s, ev)
			want, ok := edges[oracleEdge{s, ev}]
			switch {
			case ok && (err != nil || got != want):
				t.Errorf("%s + %s = %s, %v; diagram %s", s, ev, got, err, want)
			case !ok && (!errors.Is(err, attempt.ErrInvalidTransition) || got != s):
				t.Errorf("%s + %s = %s, %v; diagram has no such edge", s, ev, got, err)
			}
		}
	}
}
