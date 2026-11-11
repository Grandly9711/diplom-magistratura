// pod-outcome-fixture pauses only conformance preflight or exercises the future
// exact-byte guard. It signs nothing and supplies no production pause/backdoor.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"pipeline-tool/internal/aprime/adapters/dsse"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
	boot "pipeline-tool/internal/aprime/bootstrap/podoutcome"
	"time"
)

func run() error {
	if len(os.Args) != 5 {
		return fmt.Errorf("fixture needs config retained request stage")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	return boot.WithService(ctx, os.Args[1], os.Args[2], os.Args[3], func(s *outcome.Service, e outcome.ExpectedFreeze) error {
		if os.Args[4] == "verify" || os.Args[4] == "poison" {
			var cfg boot.Config
			data, err := os.ReadFile(os.Args[1])
			if err != nil || json.Unmarshal(data, &cfg) != nil {
				return fmt.Errorf("fixture config")
			}
			var pc base.Config
			data, err = os.ReadFile(cfg.ObservationFile)
			if err != nil || json.Unmarshal(data, &pc) != nil {
				return fmt.Errorf("fixture Pod config")
			}
			tls, err := securetls.New(pc.Database.TLS)
			if err != nil {
				return err
			}
			store, err := observationstore.ConnectPodOutcome(ctx, observationstore.Options{Address: pc.Database.Address, Port: pc.Database.Port, Database: pc.Database.Name, User: pc.Database.User, TLS: tls}, pc.Scope.StoreID)
			if err != nil {
				return err
			}
			defer store.Close(context.Background())
			live, err := store.LoadPodOutcome(ctx, e.Outcome.FinalizationID, cfg.Authority.Anchor.AuthorityID)
			if err != nil {
				return err
			}
			stored, err := store.ReadFrozenPodOutcome(ctx, e.Outcome.Pod.Work.AttemptID)
			if err != nil {
				return err
			}
			if os.Args[4] == "poison" {
				stored.Payload = append(stored.Payload, ' ')
				stored.PayloadDigest = outcomecrypto.Digest(stored.Payload)
				pae, err := dsse.PAE(outcome.PayloadType, stored.Payload)
				if err != nil {
					return err
				}
				stored.SigningInputDigest = outcomecrypto.Digest(pae)
			}
			verified, err := s.VerifyFrozen(ctx, e.Outcome, live, stored)
			if err != nil {
				return err
			}
			return json.NewEncoder(os.Stdout).Encode(struct {
				Verified      bool
				PayloadDigest string
			}{true, verified.PayloadDigest})
		}
		p, err := s.Prepare(ctx, e)
		if err != nil {
			return err
		}
		if err = json.NewEncoder(os.Stdout).Encode(struct {
			Stage     string
			Candidate any
		}{"prepared", p.Details()}); err != nil {
			return err
		}
		var reply string
		if _, err = fmt.Fscanln(os.Stdin, &reply); err != nil || reply != "continue" {
			return fmt.Errorf("fixture continuation missing")
		}
		r, err := s.Freeze(ctx, p)
		if err != nil {
			return err
		}
		return json.NewEncoder(os.Stdout).Encode(r)
	})
}
func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
