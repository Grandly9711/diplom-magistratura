// pod-selection-fixture keeps an opaque proposal in memory or pauses its locked
// verifier callback. This explicit conformance binary has no production pause hook.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/podselection"
)

// ledger wraps the Pod selection store so a test can pause a verified snapshot under
// lock. Selection is rechecked on continuation before the underlying store may record the
// proposed binding.
type ledger struct {
	*observationstore.PodSelectionStore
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

// CommitPodSelection forwards the candidate binding and runs the real check in the
// transaction. In the locked-stage case the second check observes any validity change
// during the pause.
func (l ledger) CommitPodSelection(ctx context.Context, e selection.Expected, b selection.Binding, check func(context.Context, selection.Snapshot) error) (selection.Receipt, error) {
	return l.PodSelectionStore.CommitPodSelection(ctx, e, b, func(ctx context.Context, s selection.Snapshot) error {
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
	var request bootstrap.Request
	b, err := os.ReadFile(os.Args[3])
	if err != nil || json.Unmarshal(b, &request) != nil {
		return fmt.Errorf("fixture request")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	return base.WithInspector(ctx, os.Args[1], os.Args[2], func(inspector *pod.Service, expected pod.Expected, c base.Connection) error {
		tls, err := securetls.New(c.TLS)
		if err != nil {
			return err
		}
		store, err := observationstore.ConnectPodSelection(ctx, observationstore.Options{Address: c.Address, Port: c.Port, Database: c.Name, User: c.User, TLS: tls}, expected.Work.StoreID)
		if err != nil {
			return err
		}
		defer store.Close(context.Background())
		service, err := selection.New(ledger{store, os.Args[4]}, inspector, observationcrypto.PodVerifier{})
		if err != nil {
			return err
		}
		proposal, err := service.Prepare(ctx, selection.Expected{SelectionID: request.SelectionID, Pod: expected, Conditions: request.Conditions})
		if err != nil {
			return err
		}
		if os.Args[4] == "prepared" {
			if err = pause("prepared"); err != nil {
				return err
			}
		}
		receipt, err := service.Record(ctx, proposal)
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
