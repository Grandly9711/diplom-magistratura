// Command attemptfixture derives historical read cases from the preceding
// UUID-native typed fixtures. The operator runner invokes it without credentials;
// it exports expected metadata, never DB authority or verified proof contents.
package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// scenario identifies one generated attempt history for the database reader experiment.
// Name labels the case, Key selects the enrolled attempt context and the two attempt IDs
// allow checks involving a predecessor.
type scenario struct {
	Name, AttemptID, PriorID string
	Key                      app.AttemptKey
}

func must(err error) {
	if err != nil {
		panic(err)
	}
}
func load(dir, name string) app.WitnessFinalizationSnapshot {
	data, err := os.ReadFile(filepath.Join(dir, name+".json"))
	must(err)
	s, err := finalizationcodec.Decode(data)
	must(err)
	return s
}
func export(dir, name string, s app.WitnessFinalizationSnapshot) {
	data, err := finalizationcodec.Encode(s)
	must(err)
	must(os.WriteFile(filepath.Join(dir, name+".json"), data, 0600))
}

// history derives original inputs through the real aggregate, including a
// cancelled predecessor before an UNKNOWN retry. No runtime writer is inferred.
func history(s app.WitnessFinalizationSnapshot, id string, multi, success bool) app.WitnessFinalizationSnapshot {
	s.Journal = []effect.JournalEntry{}
	begin := func(id string) {
		next, err := s.Work.Effect.BeginAttempt(id)
		must(err)
		s.Work.Effect = next
		s.Journal = append(s.Journal, effect.JournalEntry{Kind: effect.BeginAttemptEntry, AttemptID: id, EffectVersion: next.Version()})
	}
	advance := func(id string, ev attempt.Event, kind effect.BasisKind) {
		in := effect.Input{Event: ev}
		if kind != "" {
			in.Basis = effect.Basis{Kind: kind, Reference: "fixture/" + id + "/" + string(kind), Binding: effect.Binding{Identity: s.Work.Key.Identity, AttemptID: id}}
		}
		if ev == attempt.GuardAllow {
			in.ReservationRef = "fixture/reservation/" + id
		}
		next, err := s.Work.Effect.Advance(id, in)
		must(err)
		a := next.Attempts()
		s.Journal = append(s.Journal, effect.JournalEntry{Kind: effect.AdvanceEntry, AttemptID: id, EffectVersion: next.Version(), AttemptVersion: a[len(a)-1].Version, Input: in})
		s.Work.Effect = next
	}
	if multi {
		prior := "00000000-0000-4000-8000-000000000888"
		begin(prior)
		advance(prior, attempt.GuardAllow, effect.GuardDecisionRecord)
		advance(prior, attempt.CancelBeforeDispatch, effect.CancellationRecord)
	}
	begin(id)
	if multi || success {
		advance(id, attempt.GuardAllow, effect.GuardDecisionRecord)
		advance(id, attempt.DispatchCommitted, effect.AuthorizedCommandRecord)
		if success {
			advance(id, attempt.ResponseReceived, effect.ReceiptRecord)
			advance(id, attempt.EffectObserved, effect.WitnessEffectRecord)
		} else {
			advance(id, attempt.DispatchUncertain, "")
		}
	}
	return s
}

func main() {
	input := flag.String("input", "", "preceding typed fixture directory")
	output := flag.String("output", "", "new absolute export directory")
	flag.Parse()
	if !filepath.IsAbs(*input) || !filepath.IsAbs(*output) {
		panic("absolute fixture paths required")
	}
	must(os.Mkdir(*output, 0700))
	var catalog []scenario
	for _, name := range []string{"Empty", "Proposed", "Update", "MultiUnknown", "Succeeded", "ZeroCompletion", "Expired", "Closed", "Completed", "Retired", "ReplacedClaim", "ForeignLOGIN", "ForeignDomain", "WrongScope", "WrongPlan", "MissingEffect", "CorruptHistory", "CommitError", "PrivateTables", "AmbiguousWrite", "Snapshot"} {
		base := "create"
		if name == "Update" {
			base = "update"
		}
		if name == "ForeignDomain" {
			base = "foreign"
		}
		seed := load(*input, base)
		id := "00000000-0000-4000-8000-000000000113"
		if name == "Update" {
			id = "00000000-0000-4000-8000-000000000313"
		}
		if name == "ZeroCompletion" {
			id = "00000000-0000-0000-0000-000000000000"
		}
		prior := ""
		if name != "Empty" && name != "AmbiguousWrite" && name != "MissingEffect" {
			seed = history(seed, id, name == "MultiUnknown", name == "Succeeded")
		}
		if name == "MultiUnknown" {
			prior = "00000000-0000-4000-8000-000000000888"
		}
		if name == "Closed" {
			seed.Work.Operation.State, seed.Work.Operation.CancelRequested = app.OperationCancelled, true
			seed.Gate.Stage = app.GateClosed
		}
		if name == "Completed" {
			seed.Work.Operation.State = app.OperationCompleted
		}
		if name == "Retired" {
			seed.Gate.Stage = app.GateSuspendedUntrusted
			seed.Gate.IncidentRef = "fixture/incident"
		}
		export(*output, name+".seed", seed)
		want := seed
		if name == "AmbiguousWrite" {
			want = history(seed, id, false, false)
		}
		export(*output, name+".expected", want)
		if name == "Snapshot" {
			next := want
			next.Gate = load(*input, "isolated").Gate
			m := next.Work.Plan.Metadata()
			fields := m.Target.Fields()
			fields.ClusterIdentity = load(*input, "isolated").Work.Placement.ClusterIdentity
			t, err := target.New(fields)
			must(err)
			m.Target = t
			p, err := plan.NewCreate(m, plan.AbsenceSnapshot{Target: t, ObservationRef: next.Work.Plan.Precondition().ObservationRef})
			must(err)
			next.Work.Plan, next.Work.Operation.Intent.Target = p, t
			next.Work.Operation.Version++
			next.Work.Placement.ClusterIdentity = fields.ClusterIdentity
			export(*output, name+".next", next)
		}
		catalog = append(catalog, scenario{Name: name, Key: seed.Work.Key, AttemptID: id, PriorID: prior})
	}
	data, err := json.Marshal(catalog)
	must(err)
	must(os.WriteFile(filepath.Join(*output, "catalog.json"), data, 0600))
	fmt.Println("exported 21 typed Attempt read cases")
}
