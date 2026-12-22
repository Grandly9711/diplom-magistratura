// absence-fixture drives the real terminal application/adapter with an opaque
// authorization retained in memory. Stdin pauses exist only in this conformance
// binary; the production entry point has no test hook or serialized capability.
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
	absence "pipeline-tool/internal/aprime/application/absencefinalization"
	selection "pipeline-tool/internal/aprime/application/observationselection"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/observation"
)

// ledger wraps the actual observation store for the absence-finalization experiment. Its
// stage can suspend the transaction after the application has checked the locked snapshot
// so the harness can observe the commit boundary.
type ledger struct {
	*observationstore.Store
	stage string
}

func pause(stage string) error {
	if err := json.NewEncoder(os.Stdout).Encode(struct{ Stage string }{stage}); err != nil {
		return err
	}
	var text string
	if _, err := fmt.Fscanln(os.Stdin, &text); err != nil || text != "continue" {
		return fmt.Errorf("fixture continuation missing")
	}
	return nil
}

// CommitAbsenceFinalization delegates to the real transaction and runs its verification
// callback before the optional locked-stage pause. The receipt still comes from the
// underlying store.
func (l ledger) CommitAbsenceFinalization(ctx context.Context, e absence.Expected, b selection.Binding, verify func(context.Context, absence.Snapshot) error) (absence.Receipt, error) {
	return l.Store.CommitAbsenceFinalization(ctx, e, b, func(ctx context.Context, s absence.Snapshot) error {
		if err := verify(ctx, s); err != nil {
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
	var request absence.Expected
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
	service, err := absence.New(ledger{store, os.Args[3]}, observationcrypto.Verifier{}, observationprojection.Codec{}, cfg.Scope, trust)
	if err != nil {
		return err
	}
	auth, err := service.Authorize(ctx, request)
	if err != nil {
		return err
	}
	if os.Args[3] == "authorized" {
		if err = pause("authorized"); err != nil {
			return err
		}
	}
	receipt, err := service.Finalize(ctx, auth)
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
