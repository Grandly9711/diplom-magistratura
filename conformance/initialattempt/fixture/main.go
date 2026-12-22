// Command initialfixture creates independent typed empty/first-attempt proposals
// and verifies SQL read documents with the existing codec/query. The disposable
// runner invokes it locally. It holds no DB/Kubernetes credentials, enrollment
// authority or signature-verification role; failures exit without a snapshot.
package main

import (
	"context"
	"crypto/sha256"
	"encoding/json"
	"flag"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"reflect"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/effect"
	"pipeline-tool/internal/aprime/plan"
	"pipeline-tool/internal/aprime/target"
)

// descriptor identifies one generated initial-attempt case by name, attempt key, gate and
// expected attempt ID. The harness uses it to address the same work when checking stored
// snapshots.
type descriptor struct {
	Name      string
	Key       app.AttemptKey
	Gate      app.GateKey
	AttemptID string
}

func uuid(n, slot int) string { return fmt.Sprintf("00000000-0000-4000-8000-%012d", n*100+slot) }

func build(name string) (app.WitnessFinalizationSnapshot, string, error) {
	n, domainN, physical := 1, 0, uuid(0, 92)
	switch name {
	case "create":
	case "sibling":
		n = 2
	case "update":
		n = 3
	case "isolated":
		n, physical = 4, uuid(0, 93)
	case "foreign":
		domainN, physical = 9, uuid(9, 92)
	default:
		return app.WitnessFinalizationSnapshot{}, "", fmt.Errorf("unknown fixture")
	}
	store := app.StoreIdentity{UUID: uuid(domainN, 90), SchemaVersion: 1, CanonicalizationVersion: 2}
	cluster := fmt.Sprintf("sha256:%x", sha256.Sum256([]byte("a-prime/physical-cluster/v1\n"+store.UUID+"\n"+physical)))
	id := effect.Identity{OperationID: uuid(n, 1), EffectID: uuid(n, 2), PlanID: uuid(n, 3)}
	key := app.AttemptKey{Store: store, Scope: app.Scope{ControlDomainID: uuid(domainN, 91), PlacementID: uuid(n, 4), CoordinationID: uuid(n, 5)}, Identity: id, WorkerID: "initial-worker", Epoch: 7}
	t, err := target.New(target.Fields{ClusterIdentity: cluster, Namespace: "apps", APIVersion: "apps/v1", Kind: "Deployment", Name: fmt.Sprintf("service-%d", n), Container: "app"})
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, "", err
	}
	m := plan.Metadata{Identity: id, Target: t, IntentRef: uuid(n, 6), IntentRevision: math.MaxInt64, PrincipalRef: uuid(n, 7), ClientRequestID: uuid(n, 8), Transport: plan.DirectMTLS, OwnerRef: uuid(n, 9), ArtifactAuthorizationRef: uuid(n, 10), DesiredStateRef: uuid(n, 11)}
	p, err := plan.NewCreate(m, plan.AbsenceSnapshot{Target: t, ObservationRef: uuid(n, 12)})
	if name == "update" {
		p, err = plan.NewUpdate(m, plan.ResourceSnapshot{Target: t, ObservationRef: uuid(n, 12), UID: "uid/server-1", ResourceVersion: "rv/9007199254740993", OwnerRef: m.OwnerRef}, plan.BindingSnapshot{Target: t, BindingRef: uuid(n, 14), UID: "uid/server-1", OwnerRef: m.OwnerRef})
	}
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, "", err
	}
	e, err := effect.New(id)
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, "", err
	}
	s := app.WitnessFinalizationSnapshot{Work: app.AttemptSnapshot{Key: key, Placement: app.Placement{ClusterIdentity: cluster, Namespace: "apps", Deployment: t.Fields().Name}, Operation: app.OperationSnapshot{ID: id.OperationID, Version: 10, State: app.OperationActive,
		Intent: app.AcceptedIntent{Target: t, IntentRef: m.IntentRef, IntentRevision: m.IntentRevision, PrincipalRef: m.PrincipalRef, ClientRequestID: m.ClientRequestID, Transport: m.Transport, OwnerRef: m.OwnerRef, ArtifactAuthorizationRef: m.ArtifactAuthorizationRef, DesiredStateRef: m.DesiredStateRef}}, Plan: p, Effect: e},
		Gate: app.GateSnapshot{Key: app.GateKey{Store: store, Cluster: app.PhysicalClusterID(physical)}, Generation: app.GateGeneration{Version: 2, AdmissionEpoch: 3}, Stage: app.GateOpen, ProfileRef: "initial-profile"}, Journal: []effect.JournalEntry{}}
	return s, uuid(n, 13), nil
}

// reader provides the single decoded witness-finalization snapshot to the initial-attempt
// fixture's application check. Reading through this adapter needs no database credential.
type reader struct {
	value app.WitnessFinalizationSnapshot
}

// LoadWitnessFinalization returns the fixture snapshot selected before the query check.
// The application query still evaluates that snapshot against the supplied request.
func (r reader) LoadWitnessFinalization(context.Context, app.AttemptKey, app.GateKey, string) (app.WitnessFinalizationSnapshot, error) {
	return r.value, nil
}

func run() error {
	mode := flag.String("mode", "", "generate typed fixtures or verify a SQL read document")
	dir := flag.String("dir", "", "new absolute export directory")
	name := flag.String("case", "create", "typed fixture name")
	file := flag.String("file", "", "returned SQL document")
	recorded := flag.Bool("recorded", false, "expect one initial Proposed")
	aid := flag.String("attempt", "", "explicit expected AttemptID")
	closed := flag.Bool("closed", false, "operator fixture closed its gate")
	flag.Parse()
	if *mode == "generate" {
		if !filepath.IsAbs(*dir) {
			return fmt.Errorf("new absolute fixture directory required")
		}
		if err := os.Mkdir(*dir, 0700); err != nil {
			return err
		}
		var descriptors []descriptor
		for _, n := range []string{"create", "sibling", "update", "isolated", "foreign"} {
			s, id, err := build(n)
			if err != nil {
				return err
			}
			data, err := finalizationcodec.Encode(s)
			if err != nil {
				return err
			}
			if err := os.WriteFile(filepath.Join(*dir, n+".json"), data, 0600); err != nil {
				return err
			}
			proposed, err := app.ProposeAttempt(s.Work.Key, s.Work, id)
			if err != nil {
				return err
			}
			after := s
			after.Work.Effect = proposed
			after.Journal = []effect.JournalEntry{{Kind: effect.BeginAttemptEntry, AttemptID: id, EffectVersion: proposed.Version()}}
			data, err = finalizationcodec.Encode(after)
			if err != nil {
				return err
			}
			if err := os.WriteFile(filepath.Join(*dir, n+"-proposed.json"), data, 0600); err != nil {
				return err
			}
			descriptors = append(descriptors, descriptor{Name: n, Key: s.Work.Key, Gate: s.Gate.Key, AttemptID: id})
		}
		data, err := json.Marshal(descriptors)
		if err != nil {
			return err
		}
		return os.WriteFile(filepath.Join(*dir, "descriptors.json"), data, 0600)
	}
	if *mode != "verify" {
		return fmt.Errorf("mode generate or verify required")
	}
	want, id, err := build(*name)
	if err != nil {
		return err
	}
	if *aid != "" {
		id = *aid
	}
	if *closed {
		want.Gate.Stage = app.GateClosed
		want.Gate.Generation.Version++
	}
	if *recorded {
		next, err := app.ProposeAttempt(want.Work.Key, want.Work, id)
		if err != nil {
			return err
		}
		want.Work.Effect = next
		want.Journal = []effect.JournalEntry{{Kind: effect.BeginAttemptEntry, AttemptID: id, EffectVersion: next.Version()}}
	}
	data, err := os.ReadFile(*file)
	if err != nil {
		return err
	}
	got, err := finalizationcodec.Decode(data)
	if err != nil {
		return fmt.Errorf("decode: %w", err)
	}
	q, err := app.NewWitnessFinalizationQueryService(reader{got}, want.Work.Key.Store)
	if err != nil {
		return err
	}
	result, err := q.ReadWitnessFinalization(context.Background(), want.Work.Key, want.Gate.Key, id)
	if err != nil {
		return fmt.Errorf("query: %w", err)
	}
	if !reflect.DeepEqual(result.Snapshot, want) {
		return fmt.Errorf("materialization differs from typed initial proposal")
	}
	fmt.Println("verified " + *name)
	return nil
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
