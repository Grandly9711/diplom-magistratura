// pod-terminal-fixture pauses an opaque authorization or its locked callback.
// It is conformance-only; production finalization has no pause/backdoor port.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/podfinalization"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
)

// ledger wraps the Pod finalization store to expose a reproducible locked-snapshot pause.
// On continuation the fixture runs the callback again so the real transaction can reject
// a proof whose validity has changed.
type ledger struct {
	*observationstore.PodFinalizationStore
	stage string
}

func pause(stage string) error {
	if err := json.NewEncoder(os.Stdout).Encode(struct{ Stage string }{stage}); err != nil {
		return err
	}
	var reply string
	if _, err := fmt.Fscanln(os.Stdin, &reply); err != nil || reply != "continue" {
		return fmt.Errorf("fixture continuation missing")
	}
	return nil
}

// CommitPodFinalization uses the store's normal transaction and verification callback.
// When the locked stage is selected, verify before and after the pause and let either
// rejection stop finalization.
func (l ledger) CommitPodFinalization(ctx context.Context, e final.Expected, b selection.Binding, check func(context.Context, final.Snapshot) error) (final.Receipt, error) {
	return l.PodFinalizationStore.CommitPodFinalization(ctx, e, b, func(ctx context.Context, s final.Snapshot) error {
		if err := check(ctx, s); err != nil {
			return err
		}
		if l.stage == "locked" {
			if err := pause("locked"); err != nil {
				return err
			}
			return check(ctx, s)
		}
		return nil
	})
}
func run() error {
	if len(os.Args) != 5 {
		return fmt.Errorf("fixture needs config retained request stage")
	}
	var r bootstrap.Request
	b, err := os.ReadFile(os.Args[3])
	if err != nil || json.Unmarshal(b, &r) != nil {
		return fmt.Errorf("fixture request")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	return base.WithInspector(ctx, os.Args[1], os.Args[2], func(inspector *pod.Service, expected pod.Expected, c base.Connection) error {
		tls, err := securetls.New(c.TLS)
		if err != nil {
			return err
		}
		store, err := observationstore.ConnectPodFinalization(ctx, observationstore.Options{Address: c.Address, Port: c.Port, Database: c.Name, User: c.User, TLS: tls}, expected.Work.StoreID)
		if err != nil {
			return err
		}
		defer store.Close(context.Background())
		service, err := final.New(ledger{store, os.Args[4]}, inspector, observationcrypto.PodVerifier{})
		if err != nil {
			return err
		}
		r.Context.Intent.Template = slices.Clone(expected.Work.Template)
		a, err := service.Authorize(ctx, final.Expected{CommandID: r.CommandID, SelectionID: r.SelectionID, PlanID: r.PlanID, PlanDigest: r.PlanDigest, Context: r.Context, Pod: expected, Conditions: r.Conditions})
		if err != nil {
			return err
		}
		if os.Args[4] == "authorized" {
			if err = pause("authorized"); err != nil {
				return err
			}
		}
		receipt, err := service.Finalize(ctx, a)
		if err != nil {
			return err
		}
		return json.NewEncoder(os.Stdout).Encode(receipt)
	})
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
