// selection-fixture is a trusted conformance driver for the real application
// and PostgreSQL adapter. It pauses an in-memory opaque proposal or locked
// callback over stdin/stdout; no runtime backdoor/test hook is added to production.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	selection "pipeline-tool/internal/aprime/application/observationselection"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/observation"
)

// ledger wraps the real selection store and optionally pauses inside its transaction
// after a successful locked-snapshot check. This gives the harness a reproducible
// observation point before the binding is committed.
type ledger struct {
	*observationstore.Store
	stage string
}

func pause(stage string) error {
	if err := json.NewEncoder(os.Stdout).Encode(struct{ Stage string }{stage}); err != nil {
		return err
	}
	var input string
	if _, err := fmt.Fscanln(os.Stdin, &input); err != nil || input != "continue" {
		return fmt.Errorf("fixture continuation missing")
	}
	return nil
}

// CommitSelection retains the real store's transaction and receipt. Its callback runs the
// normal application check and optionally waits at the locked stage before returning
// control to the store.
func (l ledger) CommitSelection(ctx context.Context, e selection.Expected, b selection.Binding, check func(context.Context, selection.Snapshot) error) (selection.Receipt, error) {
	return l.Store.CommitSelection(ctx, e, b, func(ctx context.Context, s selection.Snapshot) error {
		if err := check(ctx, s); err != nil {
			return err
		}
		if l.stage == "locked" {
			return pause("locked")
		}
		return nil
	})
}
func run() error {
	if len(os.Args) != 4 {
		return fmt.Errorf("fixture needs config request pause-stage")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	var cfg bootstrap.Config
	var request selection.Expected
	for path, dst := range map[string]any{os.Args[1]: &cfg, os.Args[2]: &request} {
		data, err := os.ReadFile(path)
		if err != nil || json.Unmarshal(data, dst) != nil {
			return fmt.Errorf("fixture config")
		}
	}
	root, err := observationcrypto.ReadPublicKey(cfg.RootPublicKey)
	if err != nil {
		return err
	}
	trust, err := observationcrypto.ReadTrust(ctx, cfg.TrustFile, cfg.TrustDigest, root)
	if err != nil {
		return err
	}
	tls, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		return err
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: tls})
	if err != nil {
		return err
	}
	defer store.Close(context.Background())
	service, err := selection.New(ledger{store, os.Args[3]}, observationcrypto.Verifier{}, observationprojection.Codec{}, cfg.Scope, trust)
	if err != nil {
		return err
	}
	proposal, err := service.Prepare(ctx, request)
	if err != nil {
		return err
	}
	if os.Args[3] == "prepared" {
		if err = pause("prepared"); err != nil {
			return err
		}
	}
	receipt, err := service.Record(ctx, proposal)
	if err != nil {
		return err
	}
	return json.NewEncoder(os.Stdout).Encode(receipt)
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
