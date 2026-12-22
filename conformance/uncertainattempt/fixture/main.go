// Command uncertaintyfixture derives Executing and Indeterminate histories with
// the real Go aggregate, before SQL runs. The disposable runner supplies exported
// initial fixtures or a read document. This tool has no database credentials,
// makes no signature/dispatch claim, and exits nonzero on any replay mismatch.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"reflect"

	"pipeline-tool/internal/adapters/postgresql/finalizationcodec"
	app "pipeline-tool/internal/aprime/application"
	"pipeline-tool/internal/aprime/attempt"
	"pipeline-tool/internal/aprime/effect"
)

// metadata exposes an attempt snapshot derived from the real aggregate to the fixture's
// application query. It lets the experiment check an uncertain attempt's historical
// metadata without opening a database.
type metadata struct{ work app.AttemptSnapshot }

// LoadAttempt supplies the already reconstructed attempt snapshot for the query under
// test. Creating or dispatching a new attempt is outside this reader's capabilities.
func (m metadata) LoadAttempt(context.Context, app.AttemptKey) (app.AttemptSnapshot, error) {
	return m.work, nil
}

func decode(path string) (app.WitnessFinalizationSnapshot, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, err
	}
	return finalizationcodec.Decode(data)
}

func save(path string, s app.WitnessFinalizationSnapshot) error {
	data, err := finalizationcodec.Encode(s)
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0600)
}

func advance(s app.WitnessFinalizationSnapshot, input effect.Input) (app.WitnessFinalizationSnapshot, error) {
	id := s.Work.Effect.Attempts()[0].ID
	next, err := s.Work.Effect.Advance(id, input)
	if err != nil {
		return app.WitnessFinalizationSnapshot{}, err
	}
	s.Work.Effect = next
	s.Journal = append(append([]effect.JournalEntry(nil), s.Journal...), effect.JournalEntry{
		Kind: effect.AdvanceEntry, AttemptID: id, EffectVersion: next.Version(),
		AttemptVersion: next.Attempts()[0].Version, Input: input,
	})
	return s, nil
}

func run() error {
	mode := flag.String("mode", "", "generate or verify")
	input := flag.String("input", "", "initial fixture directory or expected document")
	output := flag.String("output", "", "new fixture directory or SQL read document")
	flag.Parse()
	if *mode == "verify" {
		want, err := decode(*input)
		if err != nil {
			return fmt.Errorf("fixture: %w", err)
		}
		got, err := decode(*output)
		if err != nil {
			return fmt.Errorf("decode: %w", err)
		}
		q, err := app.NewAttemptQueryService(metadata{got.Work}, want.Work.Key.Store)
		if err != nil {
			return err
		}
		id := want.Work.Effect.Attempts()[0].ID
		if _, err = q.ReadAttempt(context.Background(), got.Work.Key, id); err != nil {
			return fmt.Errorf("query: %w", err)
		}
		if !reflect.DeepEqual(got.Work.Effect, want.Work.Effect) || !reflect.DeepEqual(got.Journal, want.Journal) ||
			!reflect.DeepEqual(got.Work.Plan, want.Work.Plan) {
			return fmt.Errorf("uncertainty proposal differs")
		}
		if _, err = got.Work.Effect.BeginAttempt("retry-is-forbidden"); !errors.Is(err, effect.ErrRetry) {
			return fmt.Errorf("uncertainty allowed retry: %v", err)
		}
		fmt.Println("verified uncertainty")
		return nil
	}
	if *mode != "generate" || !filepath.IsAbs(*input) || !filepath.IsAbs(*output) {
		return fmt.Errorf("generate requires absolute fixture paths")
	}
	if err := os.Mkdir(*output, 0700); err != nil {
		return err
	}
	for _, name := range []string{"create", "sibling", "update", "isolated", "foreign"} {
		s, err := decode(filepath.Join(*input, name+"-proposed.json"))
		if err != nil {
			return err
		}
		binding := effect.Binding{Identity: s.Work.Key.Identity, AttemptID: s.Work.Effect.Attempts()[0].ID}
		s, err = advance(s, effect.Input{Event: attempt.GuardAllow, ReservationRef: "reservation/" + binding.AttemptID,
			Basis: effect.Basis{Kind: effect.GuardDecisionRecord, Reference: "guard/" + binding.AttemptID, Binding: binding}})
		if err != nil {
			return err
		}
		s, err = advance(s, effect.Input{Event: attempt.DispatchCommitted,
			Basis: effect.Basis{Kind: effect.AuthorizedCommandRecord, Reference: "command/" + binding.AttemptID, Binding: binding}})
		if err != nil {
			return err
		}
		if err = save(filepath.Join(*output, name+"-executing.json"), s); err != nil {
			return err
		}
		s, err = advance(s, effect.Input{Event: attempt.DispatchUncertain})
		if err != nil {
			return err
		}
		if err = save(filepath.Join(*output, name+"-uncertain.json"), s); err != nil {
			return err
		}
	}
	fmt.Println("generated uncertainty fixtures")
	return nil
}

func main() {
	if err := run(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
