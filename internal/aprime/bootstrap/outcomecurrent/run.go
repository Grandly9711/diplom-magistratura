// Package outcomecurrent composes public-only checkpoint adoption and current
// outcome verification. It loads no private key/credential and wires no socket,
// database, KMS or Kubernetes adapter. Time comes from the process wall clock.
package outcomecurrent

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	obs "pipeline-tool/internal/aprime/application/observation"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

// Config is independent operator public provisioning. Floor must be retained
// outside the checkpoint's rollback domain; roots and baseline envelope pins are
// external. AsOf/credentials/endpoints/inline root bytes are unknown and refuse.
type Config struct {
	CheckpointDirectory                                    string
	Floor                                                  current.Floor
	MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds int64
	Scope                                                  obs.Scope
	Outcome                                                struct {
		AuthorityFile, BaselineFile, RootPublicKey string
		Authority                                  freeze.Anchor
		State                                      offline.StateAnchor
	}
	Witness struct {
		TrustFile, TrustDigest, BaselineFile, RootPublicKey string
		State                                               offline.StateAnchor
	}
}

// wallClock supplies the verification instant to the current-outcome consumer. Signed
// validity intervals and the retained checkpoint govern the result at this independently
// sampled time.
type wallClock struct{}

// Now returns local process time in UTC for the consumer's freshness check.
func (wallClock) Now() time.Time { return time.Now().UTC() }

// Service reads bounded public config/roots/baselines and opens a preprovisioned
// checkpoint. No operation initializes missing state; methods perform actual
// crypto and trusted-clock checks under its lock. No resource cleanup is needed.
func Service(path string) (*current.Service, error) {
	b, err := file(path, 65536)
	var c Config
	if err != nil || strictjson.Decode(b, &c, 65536) != nil {
		return nil, current.ErrCurrent
	}
	p, cfg, err := Wiring(c)
	if err != nil {
		return nil, err
	}
	return current.New(p, cfg)
}

// Wiring reads only explicit public enrollment and opens the local file store.
// Online fenced composition reuses these same verifiers/clock, then wraps Store;
// no network/credential/private-key capability is created here.
func Wiring(c Config) (current.Ports, current.Config, error) {
	p, cfg, err := Validation(c)
	if err != nil {
		return current.Ports{}, current.Config{}, err
	}
	store, err := trustcheckpointfile.Open(c.CheckpointDirectory)
	if err != nil {
		return current.Ports{}, current.Config{}, err
	}
	p.Store = store
	return p, cfg, nil
}

// Validation reads explicit public roots/baselines and creates the actual
// verifiers/clock without opening a cache. Recovery tools use historical
// InspectCheckpoint only; Store is deliberately unset and grants no persistence.
func Validation(c Config) (current.Ports, current.Config, error) {
	or, err := observationcrypto.ReadPublicKey(c.Outcome.RootPublicKey)
	if err != nil {
		return current.Ports{}, current.Config{}, current.ErrCurrent
	}
	wr, err := observationcrypto.ReadPublicKey(c.Witness.RootPublicKey)
	if err != nil {
		return current.Ports{}, current.Config{}, current.ErrCurrent
	}
	c.Outcome.Authority.RootPublicKey = or
	c.Outcome.State.RootPublicKey = or
	c.Witness.State.RootPublicKey = wr
	t := offline.Config{Scope: c.Scope, MaxSnapshotAgeMilliseconds: c.MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds: c.MaxEvidenceAgeMilliseconds, Authority: c.Outcome.Authority, OutcomeState: c.Outcome.State, WitnessState: c.Witness.State, WitnessBundleDigest: c.Witness.TrustDigest}
	if t.AuthorityEnvelope, err = file(c.Outcome.AuthorityFile, 16384); err != nil {
		return current.Ports{}, current.Config{}, err
	}
	if t.WitnessBundle, err = file(c.Witness.TrustFile, 16384); err != nil {
		return current.Ports{}, current.Config{}, err
	}
	if t.OutcomeStateEnvelope, err = file(c.Outcome.BaselineFile, 16384); err != nil {
		return current.Ports{}, current.Config{}, err
	}
	if t.WitnessStateEnvelope, err = file(c.Witness.BaselineFile, 16384); err != nil {
		return current.Ports{}, current.Config{}, err
	}
	p := current.Ports{Clock: wallClock{}, Codec: trustcheckpointfile.Codec{}, Verify: offline.Ports{Authority: outcomecrypto.Verifier{}, WitnessAuthority: observationcrypto.Verifier{}, States: outcomecrypto.Verifier{}, Envelope: outcomecrypto.Verifier{}, Document: outcomecodec.Codec{}, Witness: observationcrypto.Verifier{}, Projection: observationprojection.Codec{}}}
	return p, current.Config{Floor: c.Floor, Trust: t}, nil
}

// RunAdopt installs one explicitly selected purpose's signed deny state and
// emits its confirmed receipt. Exit 0 is an administrative checkpoint result,
// never CI deployment success. Validation/persistence error emits nothing.
func RunAdopt(ctx context.Context, configPath, purpose, bundlePath string, output io.Writer) error {
	s, err := Service(configPath)
	if err != nil {
		return err
	}
	b, err := file(bundlePath, 65536)
	if err != nil {
		return err
	}
	r, err := s.Adopt(ctx, purpose, b)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(r)
}

// RunVerify emits a verified non-success outcome only after crypto, freshness
// and confirmed checkpoint persistence. The CLI always exits 3 for that valid
// absence, 1 on error; configuration/candidate cannot supply an assessment time.
func RunVerify(ctx context.Context, configPath, expectedPath, envelopePath string, output io.Writer) error {
	s, err := Service(configPath)
	if err != nil {
		return err
	}
	b, err := file(expectedPath, 3<<20)
	var e offline.Expected
	if err != nil || strictjson.Decode(b, &e, 3<<20) != nil {
		return current.ErrCurrent
	}
	e.Context.Intent.Template = append([]byte(nil), e.Work.Template...)
	b, err = file(envelopePath, 2<<20)
	if err != nil {
		return err
	}
	r, err := s.Verify(ctx, e, b)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(r)
}

func file(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, current.ErrCurrent
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() > limit {
		return nil, current.ErrCurrent
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, current.ErrCurrent
	}
	return b, nil
}
