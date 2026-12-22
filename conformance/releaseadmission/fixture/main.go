// This developer-only executable drives the real application/adapter on the
// runner's disposable mTLS database. Its generated configuration is not a
// production intake/config codec or an external trust-bundle implementation.
package main

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorstore"
	"pipeline-tool/internal/aprime/adapters/releasecrypto"
	"pipeline-tool/internal/aprime/adapters/releasestore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/application/executor"
	app "pipeline-tool/internal/aprime/application/releaseadmission"
	"pipeline-tool/internal/aprime/application/releaseauth"
)

// config carries the release-admission experiment's retained intent, signed release,
// public verification key, template and database enrollment. Stage selects the
// application entry point, and optional signal paths allow the test to pause after
// verification.
type config struct {
	Stage                           string
	Policy                          app.Policy
	Context                         app.Context
	Material                        releaseauth.Material
	Template, PublicKey             []byte
	Guard                           app.GuardRequest
	Marker                          application.DispatchMarkerRef
	Origin                          app.WorkloadOrigin
	Head                            int64
	AfterVerifySignal, ContinueFile string
	Database                        struct {
		Address             string
		Port                uint16
		Name, User, Purpose string
		TLS                 securetls.Options
	}
}

// readUse opens a fresh mTLS connection and reads the live executor snapshot.
// The caller records the database refusal separately from a connection failure.
func readUse(ctx context.Context, cfg config, dbTLS *tls.Config) error {
	db, err := executorstore.Connect(ctx, executorstore.Options{
		Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: dbTLS,
	})
	if err != nil {
		return fmt.Errorf("connect: %w", err)
	}
	defer db.Close(context.Background())
	snapshot, err := db.Recheck(ctx, executor.Expected{Marker: cfg.Marker})
	if err != nil {
		return fmt.Errorf("recheck: %w", err)
	}
	return json.NewEncoder(os.Stdout).Encode(map[string]string{
		"useState": string(snapshot.UseState), "invocationID": snapshot.InvocationID,
		"attempt": snapshot.Command.AttemptID, "command": snapshot.Command.CommandRef, "guard": snapshot.Command.GuardRef,
	})
}

// policy gives the fixture a single selected release policy. Each application check reads
// this value through the current-policy port.
type policy struct{ current app.Policy }

// Current supplies the test policy selected when the harness configured this invocation,
// allowing the real admission service to compare the retained material to it.
func (p policy) Current(context.Context, string) (app.Policy, error) { return p.current, nil }

// barrier wraps the real verifier only in this fixture, allowing an operator
// policy change after crypto while the transaction is open. It never fabricates
// Decoded or skips signature verification; cancellation/timeout returns zero.
type barrier struct{ signal, proceed string }

// Verify performs the actual release signature check. When a pause is requested it
// signals the harness after success and waits for a continuation or cancellation before
// returning the decoded material.
func (b barrier) Verify(ctx context.Context, m releaseauth.Material, a releaseauth.Authority) (releaseauth.Decoded, error) {
	decoded, err := (releasecrypto.Verifier{}).Verify(ctx, m, a)
	if err != nil || b.signal == "" {
		return decoded, err
	}
	if err = os.WriteFile(b.signal, []byte("verified"), 0600); err != nil {
		return releaseauth.Decoded{}, err
	}
	ticker := time.NewTicker(10 * time.Millisecond)
	defer ticker.Stop()
	for {
		if _, err = os.Stat(b.proceed); err == nil {
			return decoded, nil
		}
		select {
		case <-ctx.Done():
			return releaseauth.Decoded{}, ctx.Err()
		case <-ticker.C:
		}
	}
}
func main() { os.Exit(run()) }
func run() int {
	if len(os.Args) != 2 {
		return 2
	}
	data, err := os.ReadFile(os.Args[1])
	if err != nil || len(data) > 4194304 {
		return 2
	}
	var cfg config
	if json.Unmarshal(data, &cfg) != nil {
		return 2
	}
	cfg.Policy.Authority.PublicKey = cfg.PublicKey
	cfg.Context.Intent.Template = cfg.Template
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()
	tls, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	if cfg.Stage == "recheck-use" {
		if err := readUse(ctx, cfg, tls); err != nil {
			fmt.Fprintln(os.Stderr, err)
			return 1
		}
		return 0
	}
	db, err := releasestore.Connect(ctx, releasestore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, Purpose: cfg.Database.Purpose, TLS: tls})
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	defer db.Close(context.Background())
	service, err := app.New(db, policy{cfg.Policy}, barrier{cfg.AfterVerifySignal, cfg.ContinueFile}, cfg.Policy.ScopeID)
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	var receipt app.Receipt
	switch cfg.Stage {
	case "authorize":
		receipt, err = service.Authorize(ctx, cfg.Context, cfg.Material)
	case "admit":
		receipt, err = service.Admit(ctx, cfg.Context, cfg.Head)
	case "admit-workload":
		receipt, err = service.AdmitWorkload(ctx, cfg.Context, cfg.Head, cfg.Origin)
	case "guard":
		receipt, err = service.Allow(ctx, cfg.Context, cfg.Guard)
	default:
		return 2
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		return 1
	}
	if json.NewEncoder(os.Stdout).Encode(receipt) != nil {
		return 2
	}
	return 0
}
