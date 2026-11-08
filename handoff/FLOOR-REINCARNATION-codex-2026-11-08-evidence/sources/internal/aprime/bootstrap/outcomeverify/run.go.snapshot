// Package outcomeverify composes the standalone read-only offline consumer.
// Inputs are public files and independent expected CI context; no DB, KMS,
// Kubernetes, ambient credential, HTTP client or private-key loader is wired.
package outcomeverify

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	obs "pipeline-tool/internal/aprime/application/observation"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
)

var errConfig = errors.New("конфигурация offline outcome verification отклонена")

// Config is public operator bootstrap outside the candidate. Snapshot envelope
// pins, floors and roots must be retained independently; AsOf is explicit clock
// input. Unknown fields (including credentials/endpoints) are rejected.
type Config struct {
	AsOf                                                   time.Time
	MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds int64
	Scope                                                  obs.Scope
	Outcome                                                struct {
		AuthorityFile, StateFile, RootPublicKey string
		Authority                               freeze.Anchor
		State                                   offline.StateAnchor
	}
	Witness struct {
		TrustFile, TrustDigest, StateFile, RootPublicKey string
		State                                            offline.StateAnchor
	}
}

// Service reads only bounded public inputs and builds a pure verifier. No clock
// or expected identity is taken from the outcome. Malformed input returns no
// service or partial expected context; calls need no cleanup/network capability.
func Service(configPath, expectedPath string) (*offline.Service, offline.Expected, error) {
	var cfg Config
	b, err := file(configPath, 65536)
	if err != nil || strictjson.Decode(b, &cfg, 65536) != nil {
		return nil, offline.Expected{}, errConfig
	}
	b, err = file(expectedPath, 3<<20)
	var expected offline.Expected
	if err != nil || strictjson.Decode(b, &expected, 3<<20) != nil {
		return nil, offline.Expected{}, errConfig
	}
	expected.Context.Intent.Template = slices.Clone(expected.Work.Template)
	root, err := observationcrypto.ReadPublicKey(cfg.Outcome.RootPublicKey)
	if err != nil {
		return nil, offline.Expected{}, errConfig
	}
	witnessRoot, err := observationcrypto.ReadPublicKey(cfg.Witness.RootPublicKey)
	if err != nil {
		return nil, offline.Expected{}, errConfig
	}
	cfg.Outcome.Authority.RootPublicKey = slices.Clone(root)
	cfg.Outcome.State.RootPublicKey = slices.Clone(root)
	cfg.Witness.State.RootPublicKey = slices.Clone(witnessRoot)
	c := offline.Config{Scope: cfg.Scope, AsOf: cfg.AsOf, MaxSnapshotAgeMilliseconds: cfg.MaxSnapshotAgeMilliseconds, MaxEvidenceAgeMilliseconds: cfg.MaxEvidenceAgeMilliseconds,
		Authority: cfg.Outcome.Authority, OutcomeState: cfg.Outcome.State, WitnessState: cfg.Witness.State, WitnessBundleDigest: cfg.Witness.TrustDigest}
	if c.AuthorityEnvelope, err = file(cfg.Outcome.AuthorityFile, 16384); err != nil {
		return nil, offline.Expected{}, errConfig
	}
	if c.OutcomeStateEnvelope, err = file(cfg.Outcome.StateFile, 16384); err != nil {
		return nil, offline.Expected{}, errConfig
	}
	if c.WitnessBundle, err = file(cfg.Witness.TrustFile, 16384); err != nil {
		return nil, offline.Expected{}, errConfig
	}
	if c.WitnessStateEnvelope, err = file(cfg.Witness.StateFile, 16384); err != nil {
		return nil, offline.Expected{}, errConfig
	}
	p := offline.Ports{Authority: outcomecrypto.Verifier{}, WitnessAuthority: observationcrypto.Verifier{}, States: outcomecrypto.Verifier{}, Envelope: outcomecrypto.Verifier{}, Document: outcomecodec.Codec{}, Witness: observationcrypto.Verifier{}, Projection: observationprojection.Codec{}}
	s, err := offline.New(p, c)
	if err != nil {
		return nil, offline.Expected{}, err
	}
	return s, expected, nil
}

// Run emits a point-in-time verified claim after all checks and returns whether
// it is CI deployment success (always false for observed absence). Validation
// failure emits nothing. It opens no sockets or credentials and writes no state;
// the CLI must return a non-success exit even for a valid absence result.
func Run(ctx context.Context, configPath, expectedPath, envelopePath string, output io.Writer) (bool, error) {
	s, expected, err := Service(configPath, expectedPath)
	if err != nil {
		return false, err
	}
	envelope, err := file(envelopePath, 2<<20)
	if err != nil {
		return false, errConfig
	}
	result, err := s.Verify(ctx, expected, envelope)
	if err != nil {
		return false, err
	}
	if err = json.NewEncoder(output).Encode(result); err != nil {
		return false, err
	}
	return result.CISuccess, nil
}

func file(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, errConfig
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() > limit {
		return nil, errConfig
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, errConfig
	}
	return b, nil
}
