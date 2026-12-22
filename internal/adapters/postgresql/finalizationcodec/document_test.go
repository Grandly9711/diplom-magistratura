package finalizationcodec

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"testing"
	"time"

	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// fixture builds expected values through live domain proposals, independently
// of Replay and the codec. Opaque IDs and all proofs are synthetic metadata.
func fixture(t *testing.T, state attempt.State, update, prior bool) app.WitnessFinalizationSnapshot {
	t.Helper()
	id := effect.Identity{OperationID: "operation/α", EffectID: "effect/1", PlanID: "plan/1"}
	targetSpec, err := target.New(target.Fields{ClusterIdentity: "registered-cluster/opaque", Namespace: "apps",
		APIVersion: "apps/v1", Kind: "Deployment", Name: "service", Container: "app"})
	check(t, err)
	m := plan.Metadata{Identity: id, Target: targetSpec, IntentRef: "intent/1", IntentRevision: math.MaxInt64,
		PrincipalRef: "principal/1", ClientRequestID: "request/1", Transport: plan.TorOnionMTLS,
		OwnerRef: "owner/1", ArtifactAuthorizationRef: "authorization/1", DesiredStateRef: "desired/1"}
	p, err := plan.NewCreate(m, plan.AbsenceSnapshot{Target: targetSpec, ObservationRef: "absence/1"})
	check(t, err)
	if update {
		p, err = plan.NewUpdate(m, plan.ResourceSnapshot{Target: targetSpec, ObservationRef: "read/1",
			UID: "uid/opaque", ResourceVersion: "rv/9007199254740993", OwnerRef: m.OwnerRef},
			plan.BindingSnapshot{Target: targetSpec, BindingRef: "binding/1", UID: "uid/opaque", OwnerRef: m.OwnerRef})
		check(t, err)
	}
	key := app.AttemptKey{Store: app.StoreIdentity{UUID: "store/opaque", SchemaVersion: 1, CanonicalizationVersion: 2},
		Scope:    app.Scope{ControlDomainID: "domain/1", PlacementID: "placement/1", CoordinationID: "scope/1"},
		WorkerID: "worker/1", Epoch: 7, Identity: id}
	s := app.WitnessFinalizationSnapshot{Work: app.AttemptSnapshot{Key: key,
		Placement: app.Placement{ClusterIdentity: m.Target.Fields().ClusterIdentity, Namespace: "apps", Deployment: "service"},
		Operation: app.OperationSnapshot{ID: id.OperationID, Version: math.MaxInt64, State: app.OperationActive,
			Intent: app.AcceptedIntent{Target: m.Target, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision,
				PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport, OwnerRef: m.OwnerRef,
				ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}}, Plan: p}}
	s.Gate = app.GateSnapshot{Key: app.GateKey{Store: key.Store, Cluster: "physical/1"},
		Generation: app.GateGeneration{Version: 4, AdmissionEpoch: 2}, Stage: app.GateOpen, ProfileRef: "profile/1",
		ScopeSetVersion: 5, MarkerTail: 6, UseLedgerVersion: 8}
	e, err := effect.New(id)
	check(t, err)
	begin := func(attemptID string) {
		e, err = e.BeginAttempt(attemptID)
		check(t, err)
		s.Journal = append(s.Journal, effect.JournalEntry{Kind: effect.BeginAttemptEntry, AttemptID: attemptID, EffectVersion: e.Version()})
	}
	advance := func(attemptID string, event attempt.Event) {
		kind := map[attempt.Event]effect.BasisKind{attempt.GuardAllow: effect.GuardDecisionRecord,
			attempt.GuardDeny: effect.GuardDecisionRecord, attempt.GuardNoOp: effect.GuardDecisionRecord,
			attempt.CancelBeforeDispatch: effect.CancellationRecord, attempt.DispatchCommitted: effect.AuthorizedCommandRecord,
			attempt.ResponseReceived: effect.ReceiptRecord, attempt.NoEffectProven: effect.NoEffectProofRecord,
			attempt.EffectObserved: effect.WitnessEffectRecord, attempt.CurrentAbsenceObserved: effect.WitnessAbsenceRecord,
			attempt.EscalateReconciliation: effect.EscalationRecord}[event]
		in := effect.Input{Event: event}
		if kind != "" {
			in.Basis = effect.Basis{Kind: kind, Reference: fmt.Sprintf("%s/proof/%d", attemptID, e.Version()),
				Binding: effect.Binding{Identity: id, AttemptID: attemptID}}
		}
		if event == attempt.GuardAllow {
			in.ReservationRef = attemptID + "/reservation"
		}
		beforeVersion, before := e.Version(), e.Attempts()[len(e.Attempts())-1]
		e, err = e.Advance(attemptID, in)
		check(t, err)
		a := e.Attempts()[len(e.Attempts())-1]
		s.Journal = append(s.Journal, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: attemptID,
			EffectVersion: e.Version(), AttemptVersion: a.Version, Input: in})
		if event == attempt.EffectObserved || event == attempt.CurrentAbsenceObserved {
			s.Record = app.WitnessFinalizationRecord{Command: app.WitnessFinalizationCommand{ID: "completion/1", Gate: s.Gate.Key,
				Scope: key.Scope, Identity: id, AttemptID: attemptID, ExpectedOperationVersion: math.MaxInt64 - 1,
				ExpectedEffectVersion: beforeVersion, ExpectedAttemptVersion: before.Version, ExpectedAttemptState: before.State,
				VerificationRef: in.Basis.Reference}, Outcome: in.Basis, SignatureCheckRef: "check/1",
				CheckedVerificationRef: in.Basis.Reference, ContentDigest: "opaque-digest", CheckedContentDigest: "opaque-digest",
				State: a.State, EffectVersion: e.Version(), AttemptVersion: a.Version, WorkerID: key.WorkerID, Epoch: key.Epoch,
				CommittedAt: time.Date(2026, 10, 17, 12, 30, 1, 123456789, time.UTC)}
		}
	}
	if prior {
		for _, old := range []string{"old-cancelled", "old-no-effect"} {
			begin(old)
			advance(old, attempt.GuardAllow)
			if old == "old-cancelled" {
				advance(old, attempt.CancelBeforeDispatch)
			} else {
				advance(old, attempt.DispatchCommitted)
				advance(old, attempt.NoEffectProven)
			}
		}
	}
	paths := map[attempt.State][]attempt.Event{
		attempt.Proposed: {}, attempt.Reserved: {attempt.GuardAllow},
		attempt.Executing:      {attempt.GuardAllow, attempt.DispatchCommitted},
		attempt.Verifying:      {attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived},
		attempt.Indeterminate:  {attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ObserveOrWait},
		attempt.Reconciling:    {attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain, attempt.ReconciliationStarted},
		attempt.Succeeded:      {attempt.GuardAllow, attempt.DispatchCommitted, attempt.ResponseReceived, attempt.EffectObserved},
		attempt.FailedNoEffect: {attempt.GuardAllow, attempt.DispatchCommitted, attempt.NoEffectProven},
		attempt.ReconciledAbsent: {attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
			attempt.ReconciliationStarted, attempt.StillUnknown, attempt.ReconciliationStarted, attempt.CurrentAbsenceObserved},
		attempt.Denied: {attempt.GuardDeny}, attempt.NoOp: {attempt.GuardNoOp},
		attempt.Cancelled: {attempt.GuardAllow, attempt.CancelBeforeDispatch},
		attempt.AttentionRequired: {attempt.GuardAllow, attempt.DispatchCommitted, attempt.DispatchUncertain,
			attempt.ReconciliationStarted, attempt.EscalateReconciliation},
	}
	if state != "" {
		begin("attempt/current")
		for _, event := range paths[state] {
			advance("attempt/current", event)
		}
		if e.Attempts()[len(e.Attempts())-1].State != state {
			t.Fatal("fixture did not reach requested state")
		}
	}
	s.Work.Effect = e
	return s
}

func check(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func fixtures(t *testing.T) map[string]app.WitnessFinalizationSnapshot {
	t.Helper()
	cases := map[string]app.WitnessFinalizationSnapshot{"empty": fixture(t, "", false, false)}
	for _, state := range []attempt.State{attempt.Proposed, attempt.Reserved, attempt.Executing, attempt.Verifying,
		attempt.Indeterminate, attempt.Reconciling, attempt.Succeeded, attempt.FailedNoEffect, attempt.ReconciledAbsent,
		attempt.Denied, attempt.NoOp, attempt.Cancelled, attempt.AttentionRequired} {
		cases[string(state)] = fixture(t, state, false, false)
	}
	cases["update_multi_attempt"] = fixture(t, attempt.Succeeded, true, true)
	s := fixture(t, attempt.ReconciledAbsent, true, true)
	s.Work.Key.WorkerID, s.Work.Key.Epoch = "new-worker/2", 8
	s.Work.Operation.State, s.Work.Operation.Superseded, s.Work.Operation.CancelRequested = app.OperationSuperseded, true, true
	s.Gate.Stage, s.Gate.IncidentRef = app.GateSuspendedUntrusted, "incident/1"
	s.Gate.Closure = app.GateClosure{ChangeID: "change/1", BarrierVersion: 3, MarkerTail: 4, ScopeSetVersion: 5, UseLedgerVersion: 6}
	cases["historical_actor_closed"] = s
	return cases
}

// decodedReader passes a decoded finalization snapshot to the application query. Tests
// exercise the metadata checks on the round-tripped document without acquiring a database
// connection.
type decodedReader struct {
	snapshot app.WitnessFinalizationSnapshot
}

func (r decodedReader) LoadWitnessFinalization(context.Context, app.AttemptKey, app.GateKey, string) (app.WitnessFinalizationSnapshot, error) {
	return r.snapshot, nil
}

// TestDocumentRoundTrip runs without PostgreSQL. The disposable runner explicitly
// sets export/import directories to run the SAME expected fixtures through real
// JSONB. Absent those variables this test makes no SQL claim and skips nothing.
func TestDocumentRoundTrip(t *testing.T) {
	cases := fixtures(t)
	export, from := os.Getenv("APRIME_CODEC_EXPORT_DIR"), os.Getenv("APRIME_CODEC_IMPORT_DIR")
	if from != "" {
		files, err := os.ReadDir(from)
		check(t, err)
		if len(files) != len(cases) {
			t.Fatal("SQL round-trip output set differs from fixture set")
		}
	}
	for name, want := range cases {
		t.Run(name, func(t *testing.T) {
			data, err := Encode(want)
			check(t, err)
			if export != "" {
				check(t, os.WriteFile(filepath.Join(export, name+".json"), data, 0600))
			}
			if from != "" {
				data, err = os.ReadFile(filepath.Join(from, name+".json"))
				check(t, err)
			}
			got, err := Decode(data)
			check(t, err)
			want.Journal = append([]effect.JournalEntry{}, want.Journal...)
			if !reflect.DeepEqual(got, want) {
				t.Fatal("materialization changed exact domain metadata")
			}
			// Domain materialization must remain consumable by the existing query.
			query, err := app.NewWitnessFinalizationQueryService(decodedReader{got}, want.Work.Key.Store)
			check(t, err)
			result, err := query.ReadWitnessFinalization(context.Background(), want.Work.Key, want.Gate.Key, "attempt/current")
			check(t, err)
			if result.Presence == app.WitnessFinalizationRecorded && result.Snapshot.Record != want.Record {
				t.Fatal("historical command/actor was replaced")
			}
			// Missing ID keeps every prior attempt and its full ordered history.
			missing := got
			missing.Record = app.WitnessFinalizationRecord{}
			query, err = app.NewWitnessFinalizationQueryService(decodedReader{missing}, want.Work.Key.Store)
			check(t, err)
			absent, err := query.ReadWitnessFinalization(context.Background(), want.Work.Key, want.Gate.Key, "missing-id")
			check(t, err)
			if absent.AttemptPresence != app.AttemptNotRecorded || !slices.Equal(absent.Snapshot.Journal, want.Journal) {
				t.Fatal("missing ID truncated Effect history")
			}
			// A second decode owns a different journal/projection; mutating one
			// result must not affect persisted bytes or any subsequent result.
			if len(got.Journal) != 0 {
				got.Journal[0].AttemptID = "changed"
			}
			again, err := Decode(data)
			check(t, err)
			if !reflect.DeepEqual(again, want) {
				t.Fatal("decoded values share mutable history")
			}
		})
	}
}

func validDocument(t *testing.T) ([]byte, document) {
	t.Helper()
	data, err := Encode(fixture(t, attempt.Succeeded, false, true))
	check(t, err)
	var d document
	check(t, json.Unmarshal(data, &d))
	return data, d
}

func assertRejected(t *testing.T, data []byte) {
	t.Helper()
	s, err := Decode(data)
	if !errors.Is(err, ErrDocument) || !reflect.DeepEqual(s, app.WitnessFinalizationSnapshot{}) {
		t.Fatal("accepted invalid document or exposed partial snapshot")
	}
}

func TestRejectsAmbiguousJSON(t *testing.T) {
	data, _ := validDocument(t)
	empty, err := Encode(fixture(t, "", false, false))
	check(t, err)
	cases := map[string][]byte{
		"unknown":       bytes.Replace(data, []byte(`"format":`), []byte(`"unknown":false,"format":`), 1),
		"duplicate":     bytes.Replace(data, []byte(`"Epoch":7`), []byte(`"Epoch":99,"Epoch":7`), 1),
		"case":          bytes.Replace(data, []byte(`"Epoch":7`), []byte(`"epoch":7`), 1),
		"missing":       bytes.Replace(data, []byte(`"CancelRequested":false,`), nil, 1),
		"null_scalar":   bytes.Replace(data, []byte(`"CancelRequested":false`), []byte(`"CancelRequested":null`), 1),
		"null_array":    bytes.Replace(empty, []byte(`"journal":[]`), []byte(`"journal":null`), 1),
		"float":         bytes.Replace(data, []byte(`"Epoch":7`), []byte(`"Epoch":7.0`), 1),
		"exponent":      bytes.Replace(data, []byte(`"Epoch":7`), []byte(`"Epoch":7e0`), 1),
		"overflow":      bytes.Replace(data, []byte(`"Epoch":7`), []byte(`"Epoch":9223372036854775808`), 1),
		"string_number": bytes.Replace(data, []byte(`"Epoch":7`), []byte(`"Epoch":"7"`), 1),
		"trailing":      append(append([]byte{}, data...), []byte(` {}`)...),
		"truncated":     data[:len(data)-1], "null_root": []byte(`null`),
		"invalid_utf8":    bytes.Replace(data, []byte("intent/1"), []byte{'x', 0xff}, 1),
		"nul":             bytes.Replace(data, []byte("intent/1"), []byte(`intent\u0000`), 1),
		"high_surrogate":  bytes.Replace(data, []byte("intent/1"), []byte(`intent\ud800`), 1),
		"low_surrogate":   bytes.Replace(data, []byte("intent/1"), []byte(`intent\udc00`), 1),
		"mismatched_pair": bytes.Replace(data, []byte("intent/1"), []byte(`intent\ud800\u0041`), 1),
	}
	for name, invalid := range cases {
		t.Run(name, func(t *testing.T) {
			if bytes.Equal(data, invalid) {
				t.Fatal("negative fixture did not alter document")
			}
			assertRejected(t, invalid)
		})
	}
}

func TestRejectsInconsistentDomainData(t *testing.T) {
	cases := map[string]func(*document){
		"format":                 func(d *document) { d.Format = "v2" },
		"plan_kind":              func(d *document) { d.Plan.Kind = "unknown" },
		"plan_target":            func(d *document) { d.Plan.Intent.Target.Namespace = "" },
		"accepted_target":        func(d *document) { d.Operation.Intent.Target.Kind = "Pod" },
		"create_uid":             func(d *document) { d.Plan.Precondition.UID = "must-not-be-discarded" },
		"create_binding":         func(d *document) { d.Plan.Precondition.BindingRef = "must-not-be-discarded" },
		"presence":               func(d *document) { d.Plan.Precondition.Presence = plan.MustBeOwned },
		"plan_identity":          func(d *document) { d.Plan.Identity.PlanID = "other-plan" },
		"effect_version":         func(d *document) { d.Effect.Version++ },
		"projection_state":       func(d *document) { d.Effect.Attempts[0].State = attempt.Succeeded },
		"projection_dispatch":    func(d *document) { d.Effect.Attempts[0].Dispatch = effect.MayHaveBeenSent },
		"projection_reservation": func(d *document) { d.Effect.Attempts[0].ReservationRef = "other-reservation" },
		"journal_gap":            func(d *document) { d.Journal = append(d.Journal[:1], d.Journal[2:]...) },
		"journal_kind":           func(d *document) { d.Journal[0].Kind = "unknown" },
		"journal_event":          func(d *document) { d.Journal[1].Input.Event = "unknown" },
		"journal_basis":          func(d *document) { d.Journal[1].Input.Basis.Kind = effect.WitnessEffectRecord },
		"journal_binding":        func(d *document) { d.Journal[1].Input.Basis.Binding.AttemptID = "foreign" },
		"journal_reservation":    func(d *document) { d.Journal[1].Input.ReservationRef = "" },
		"attempt_version":        func(d *document) { d.Journal[1].AttemptVersion++ },
		"effect_entry_version":   func(d *document) { d.Journal[1].EffectVersion++ },
		"drop_prior":             func(d *document) { d.Journal = d.Journal[7:] },
		"empty_completion":       func(d *document) { d.Record = &app.WitnessFinalizationRecord{} },
	}
	for name, damage := range cases {
		t.Run(name, func(t *testing.T) {
			_, d := validDocument(t)
			damage(&d)
			data, err := json.Marshal(d)
			check(t, err)
			assertRejected(t, data)
		})
	}
	_, d := validDocument(t)
	d.Journal = nil
	data, err := json.Marshal(d)
	check(t, err)
	t.Run("null_journal", func(t *testing.T) { assertRejected(t, data) })
}

func TestUnicodeStringsStayExact(t *testing.T) {
	for _, value := range []string{"ref/🚀/�", `ref/\ud800`, "ref/\"quoted\"", "ref/slash/", "ref/é/é"} {
		t.Run(value, func(t *testing.T) {
			data, _ := validDocument(t)
			literal, err := json.Marshal(value)
			check(t, err)
			data = bytes.ReplaceAll(data, []byte(`"intent/1"`), literal)
			s, err := Decode(data)
			check(t, err)
			if s.Work.Plan.Metadata().IntentRef != value || s.Work.Operation.Intent.IntentRef != value {
				t.Fatal("opaque string normalized")
			}
		})
	}
	data, _ := validDocument(t)
	data = bytes.ReplaceAll(data, []byte(`"intent/1"`), []byte(`"ref/\ud83d\ude80\/end"`))
	s, err := Decode(data)
	check(t, err)
	if s.Work.Plan.Metadata().IntentRef != "ref/🚀/end" {
		t.Fatal("paired Unicode or escaped slash rejected/changed")
	}
}

func TestEncodeRejectsUnicodeLoss(t *testing.T) {
	for name, value := range map[string]string{"invalid_utf8": string([]byte{'x', 0xff}), "nul": "ref\x00x"} {
		t.Run(name, func(t *testing.T) {
			s := fixture(t, attempt.Succeeded, false, false)
			s.Record.ContentDigest = value
			data, err := Encode(s)
			if !errors.Is(err, ErrDocument) || data != nil {
				t.Fatal("opaque string normalized during Encode")
			}
		})
	}
}

// The codec transports metadata; the existing application still rejects a
// coherent-looking document for another key/intent or with forged completion
// bindings. It must not normalize those assertions to the expected request.
func TestQueryRejectsDecodedMismatches(t *testing.T) {
	for _, name := range []string{"store", "intent", "digest", "future_actor", "same_epoch_holder", "gate"} {
		t.Run(name, func(t *testing.T) {
			original := fixture(t, attempt.Succeeded, true, true)
			data, err := Encode(original)
			check(t, err)
			var d document
			check(t, json.Unmarshal(data, &d))
			switch name {
			case "store":
				d.Key.Store.UUID = "foreign-store"
			case "intent":
				d.Operation.Intent.IntentRef = "foreign-intent"
			case "digest":
				d.Record.CheckedContentDigest = "foreign-digest"
			case "future_actor":
				d.Record.Epoch++
			case "same_epoch_holder":
				d.Record.WorkerID = "foreign-holder"
			case "gate":
				d.Gate.Key.Cluster = "foreign-parent"
			}
			data, err = json.Marshal(d)
			check(t, err)
			got, err := Decode(data)
			check(t, err)
			q, err := app.NewWitnessFinalizationQueryService(decodedReader{got}, original.Work.Key.Store)
			check(t, err)
			result, err := q.ReadWitnessFinalization(context.Background(), original.Work.Key, original.Gate.Key, "attempt/current")
			if err == nil || !reflect.DeepEqual(result, app.WitnessFinalizationReadResult{}) {
				t.Fatal("query accepted decoded foreign context/proof")
			}
		})
	}
}

// TestV1Golden freezes the complete v1 wire shape. Adding a public DTO field
// cannot silently alter the format while all fixtures regenerate from that DTO.
func TestV1Golden(t *testing.T) {
	data, err := os.ReadFile("testdata/v1-update-multi.json")
	check(t, err)
	want := fixture(t, attempt.Succeeded, true, true)
	encoded, err := Encode(want)
	check(t, err)
	if !bytes.Equal(bytes.TrimSpace(data), encoded) {
		t.Fatal("v1 golden shape changed without format migration")
	}
	got, err := Decode(data)
	check(t, err)
	if !reflect.DeepEqual(got, want) {
		t.Fatal("v1 golden domain materialization changed")
	}
}

func FuzzDecode(f *testing.F) {
	f.Add([]byte(`null`))
	f.Add([]byte(`{"format":"aprime.witness-finalization-read/v1"}`))
	data, err := os.ReadFile("testdata/v1-update-multi.json")
	if err != nil {
		f.Fatal(err)
	}
	f.Add(data)
	f.Fuzz(func(t *testing.T, data []byte) {
		s, err := Decode(data)
		if err != nil {
			if !errors.Is(err, ErrDocument) || !reflect.DeepEqual(s, app.WitnessFinalizationSnapshot{}) {
				t.Fatal("decoder error exposed partial data")
			}
			return
		}
		next, err := Encode(s)
		check(t, err)
		if strings.TrimSpace(string(next)) == "" {
			t.Fatal("accepted document cannot be encoded")
		}
	})
}
