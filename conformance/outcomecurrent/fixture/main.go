// current-fixture uses the real application/crypto/file adapter and wall clock.
// Pauses surround the actual file lock or confirmed persistence solely to expose
// cross-process races/crash boundaries on owned public-only test directories.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/outcomecurrent"
)

// clock supplies live UTC time to the fixture's current-outcome consumer. Validity checks
// therefore use the time of the verification process when the harness resumes it.
type clock struct{}

// Now supplies the UTC wall-clock sample consumed by the test's current-trust decision.
func (clock) Now() time.Time { return time.Now().UTC() }

// store wraps checkpoint updates and exposes named observation points around lock
// acquisition and persistence. The fixture can pause an invocation to distinguish an
// in-progress check from a completed update.
type store struct {
	current.Store
	mode string
}

func event(stage string) error {
	return json.NewEncoder(os.Stdout).Encode(struct{ Stage string }{stage})
}
func pause(stage string) error {
	if e := event(stage); e != nil {
		return e
	}
	var text string
	if _, e := fmt.Fscanln(os.Stdin, &text); e != nil || text != "continue" {
		return fmt.Errorf("fixture continuation missing")
	}
	return nil
}

// Update forwards the real checkpoint change and emits or waits at the selected stage. A
// pause after persistence takes place only when the underlying update has returned
// success.
func (s store) Update(ctx context.Context, change func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	if s.mode == "adopt-observe" {
		if e := event("enter"); e != nil {
			return current.Head{}, e
		}
	}
	h, e := s.Store.Update(ctx, func(ctx context.Context, h current.Head) (current.Head, error) {
		if s.mode == "adopt-observe" {
			if e := event("acquired"); e != nil {
				return current.Head{}, e
			}
		}
		n, e := change(ctx, h)
		if e == nil && s.mode == "verify-locked" {
			e = pause("locked")
		}
		return n, e
	})
	if e == nil && s.mode == "adopt-persisted" {
		e = pause("persisted")
	}
	return h, e
}
func run() (int, error) {
	if len(os.Args) != 5 {
		return 1, fmt.Errorf("fixture needs config mode expected/enrollment envelope/bundle")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	b, e := os.ReadFile(os.Args[1])
	var c bootstrap.Config
	if e != nil || strictjson.Decode(b, &c, 65536) != nil {
		return 1, fmt.Errorf("fixture config")
	}
	or, e := observationcrypto.ReadPublicKey(c.Outcome.RootPublicKey)
	if e != nil {
		return 1, e
	}
	wr, e := observationcrypto.ReadPublicKey(c.Witness.RootPublicKey)
	if e != nil {
		return 1, e
	}
	c.Outcome.Authority.RootPublicKey = or
	c.Outcome.State.RootPublicKey = or
	c.Witness.State.RootPublicKey = wr
	t := offline.Config{Scope: c.Scope, Authority: c.Outcome.Authority, OutcomeState: c.Outcome.State, WitnessState: c.Witness.State, WitnessBundleDigest: c.Witness.TrustDigest, MaxSnapshotAgeMilliseconds: c.MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds: c.MaxEvidenceAgeMilliseconds}
	for path, dst := range map[string]*[]byte{c.Outcome.AuthorityFile: &t.AuthorityEnvelope, c.Outcome.BaselineFile: &t.OutcomeStateEnvelope, c.Witness.TrustFile: &t.WitnessBundle, c.Witness.BaselineFile: &t.WitnessStateEnvelope} {
		*dst, e = os.ReadFile(path)
		if e != nil {
			return 1, e
		}
	}
	file, e := trustcheckpointfile.Open(c.CheckpointDirectory)
	if e != nil {
		return 1, e
	}
	p := current.Ports{Store: store{file, os.Args[2]}, Clock: clock{}, Codec: trustcheckpointfile.Codec{}, Verify: offline.Ports{Authority: outcomecrypto.Verifier{}, WitnessAuthority: observationcrypto.Verifier{}, States: outcomecrypto.Verifier{}, Envelope: outcomecrypto.Verifier{}, Document: outcomecodec.Codec{}, Witness: observationcrypto.Verifier{}, Projection: observationprojection.Codec{}}}
	s, e := current.New(p, current.Config{Floor: c.Floor, Trust: t})
	if e != nil {
		return 1, e
	}
	if strings.HasPrefix(os.Args[2], "adopt-") {
		b, e = os.ReadFile(os.Args[4])
		if e != nil {
			return 1, e
		}
		r, e := s.Adopt(ctx, os.Args[3], b)
		if e != nil {
			return 1, e
		}
		return 0, json.NewEncoder(os.Stdout).Encode(r)
	}
	b, e = os.ReadFile(os.Args[3])
	var expected offline.Expected
	if e != nil || strictjson.Decode(b, &expected, 3<<20) != nil {
		return 1, fmt.Errorf("fixture expected")
	}
	expected.Context.Intent.Template = append([]byte(nil), expected.Work.Template...)
	b, e = os.ReadFile(os.Args[4])
	if e != nil {
		return 1, e
	}
	r, e := s.Verify(ctx, expected, b)
	if e != nil {
		return 1, e
	}
	return 3, json.NewEncoder(os.Stdout).Encode(r)
}
func main() {
	code, e := run()
	if e != nil {
		fmt.Fprintln(os.Stderr, e)
		code = 1
	}
	os.Exit(code)
}
