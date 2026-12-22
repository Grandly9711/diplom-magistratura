// freeze-fixture retains real opaque proposals in memory and pauses before or
// inside Commit for conformance races. Production has no pause hook or serialized
// signing capability; every loaded credential here belongs to the owned stand.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/observation"
)

// ledger exposes the locked stage of the real absence-outcome freeze transaction. The
// fixture can hold the verified candidate while the surrounding experiment observes
// another operation.
type ledger struct {
	*observationstore.Store
	stage string
}

func pause(stage string, candidate freeze.Candidate) error {
	if err := json.NewEncoder(os.Stdout).Encode(struct {
		Stage     string
		Candidate freeze.Candidate
	}{stage, candidate}); err != nil {
		return err
	}
	var text string
	if _, err := fmt.Fscanln(os.Stdin, &text); err != nil || text != "continue" {
		return fmt.Errorf("fixture continuation missing")
	}
	return nil
}

// CommitOutcomeFreeze delegates to the real store and pauses only after the supplied
// application verifier has returned a candidate. A failed check or failed continuation
// yields no candidate to commit.
func (l ledger) CommitOutcomeFreeze(ctx context.Context, e freeze.Expected, authority string, check func(context.Context, freeze.Snapshot) (freeze.Candidate, error)) (freeze.Receipt, error) {
	return l.Store.CommitOutcomeFreeze(ctx, e, authority, func(ctx context.Context, snapshot freeze.Snapshot) (freeze.Candidate, error) {
		candidate, err := check(ctx, snapshot)
		if err != nil {
			return freeze.Candidate{}, err
		}
		if l.stage == "locked" {
			if err := pause("locked", candidate); err != nil {
				return freeze.Candidate{}, err
			}
		}
		return candidate, nil
	})
}
func run() error {
	if len(os.Args) != 4 {
		return fmt.Errorf("fixture needs config request stage")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 45*time.Second)
	defer cancel()
	var cfg bootstrap.FreezeConfig
	var request freeze.Expected
	for path, dst := range map[string]any{os.Args[1]: &cfg, os.Args[2]: &request} {
		b, err := os.ReadFile(path)
		if err != nil || strictjson.Decode(b, dst, 3<<20) != nil {
			return fmt.Errorf("fixture input")
		}
	}
	o := cfg.Observation
	request.Outcome.Context.Intent.Template = slices.Clone(request.Outcome.Work.Template)
	wr, err := observationcrypto.ReadPublicKey(o.RootPublicKey)
	if err != nil {
		return err
	}
	trust, err := observationcrypto.ReadTrust(ctx, o.TrustFile, o.TrustDigest, wr)
	if err != nil {
		return err
	}
	root, err := observationcrypto.ReadPublicKey(cfg.Authority.RootPublicKey)
	if err != nil {
		return err
	}
	anchor := cfg.Authority.Anchor
	anchor.RootPublicKey = root
	envelope, err := os.ReadFile(cfg.Authority.File)
	if err != nil {
		return err
	}
	tls, err := securetls.New(o.Database.TLS)
	if err != nil {
		return err
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{Address: o.Database.Address, Port: o.Database.Port, Database: o.Database.Name, User: o.Database.User, TLS: tls})
	if err != nil {
		return err
	}
	defer store.Close(context.Background())
	service, err := freeze.New(ledger{store, os.Args[3]}, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, outcomecodec.Codec{}, outcomecrypto.Verifier{}, o.Scope, trust, anchor, envelope)
	if err != nil {
		return err
	}
	proposal, err := service.Prepare(ctx, request)
	if err != nil {
		return err
	}
	if os.Args[3] == "prepared" {
		if err := pause("prepared", proposal.Details()); err != nil {
			return err
		}
	}
	receipt, err := service.Commit(ctx, proposal)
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
