// Package podoutcome composes the explicitly versioned unsigned v2 outcome
// preparation/freeze and historical recovery. No KMS/token/private outcome key
// or Kubernetes capability is read or passed to the application.
package podoutcome

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"os"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/outcomecodec"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	freeze "pipeline-tool/internal/aprime/application/outcomefreeze"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
	"slices"
	"time"
)

// Config pins a trusted strict Pod bootstrap file and separate public v2 policy.
// All files are operator inputs outside candidate DB; no signing config exists.
type Config struct {
	Version, ObservationFile string
	Authority                struct {
		File, RootPublicKey string
		Anchor              freeze.Anchor
	}
}

// Request retains independent authenticated CI/plan and confirmed terminal
// versions. Exact work/head/qualification is injected only from retained.json.
type Request struct {
	CommandID string
	Outcome   struct {
		FinalizationID, PlanID, PlanDigest string
		AttemptVersion, OperationVersion   int64
		Context                            intake.Context
	}
}

func read(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, outcome.ErrOutcome
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() > limit {
		return nil, outcome.ErrOutcome
	}
	data, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(data)) > limit {
		return nil, outcome.ErrOutcome
	}
	return data, nil
}
func connect(ctx context.Context, c base.Connection, storeID string) (*observationstore.PodOutcomeStore, error) {
	tls, err := securetls.New(c.TLS)
	if err != nil {
		return nil, outcome.ErrOutcome
	}
	return observationstore.ConnectPodOutcome(ctx, observationstore.Options{Address: c.Address, Port: c.Port, Database: c.Name, User: c.User, TLS: tls}, storeID)
}

// WithService keeps public bootstrap and separate primary inspector/head/ledger
// connections alive only for the synchronous callback. Conformance may retain
// a proposal in memory; production has no pause hook or signing capability.
func WithService(ctx context.Context, configPath, retainedPath, requestPath string, use func(*outcome.Service, outcome.ExpectedFreeze) error) error {
	var cfg Config
	data, err := read(configPath, 65536)
	if err != nil || use == nil || strictjson.Decode(data, &cfg, 65536) != nil || cfg.Version != "aprime-pod-outcome-process/v2" {
		return outcome.ErrOutcome
	}
	var request Request
	data, err = read(requestPath, 65536)
	if err != nil || strictjson.Decode(data, &request, 65536) != nil {
		return outcome.ErrOutcome
	}
	var pc base.Config
	data, err = read(cfg.ObservationFile, 1<<20)
	if err != nil || strictjson.Decode(data, &pc, 1<<20) != nil {
		return outcome.ErrOutcome
	}
	root, err := observationcrypto.ReadPublicKey(cfg.Authority.RootPublicKey)
	if err != nil {
		return outcome.ErrOutcome
	}
	witnessRoot, err := observationcrypto.ReadPublicKey(pc.RootPublicKey)
	if err != nil || bytes.Equal(root, witnessRoot) || bytes.Equal(root, pc.Qualification.PublicKey) {
		return outcome.ErrOutcome
	}
	anchor := cfg.Authority.Anchor
	anchor.RootPublicKey = slices.Clone(root)
	envelope, err := read(cfg.Authority.File, 16384)
	if err != nil || outcomecrypto.Digest(root) != anchor.RootKeyDigest || anchor.RootKeyDigest != pc.Qualification.Expected.SeparateKeys.Outcome || outcomecrypto.Digest(envelope) != anchor.BundleDigest {
		return outcome.ErrOutcome
	}
	return base.WithInspector(ctx, cfg.ObservationFile, retainedPath, func(inspector *pod.Service, expected pod.Expected, database base.Connection) error {
		store, err := connect(ctx, database, expected.Work.StoreID)
		if err != nil {
			return outcome.ErrOutcome
		}
		defer func() {
			close, cancel := context.WithTimeout(context.Background(), time.Second)
			defer cancel()
			_ = store.Close(close)
		}()
		service, err := outcome.New(store, inspector, observationcrypto.PodVerifier{}, outcomecodec.Codec{}, outcomecrypto.PodVerifier{}, anchor, envelope)
		if err != nil {
			return outcome.ErrOutcome
		}
		request.Outcome.Context.Intent.Template = slices.Clone(expected.Work.Template)
		e := request.Outcome
		return use(service, outcome.ExpectedFreeze{CommandID: request.CommandID, Outcome: outcome.Expected{FinalizationID: e.FinalizationID, PlanID: e.PlanID, PlanDigest: e.PlanDigest, AttemptVersion: e.AttemptVersion, OperationVersion: e.OperationVersion, Context: e.Context, Pod: expected}})
	})
}

// RunPrepare emits explicitly unsigned preflight bytes after actual verification.
// It stores nothing and cannot yield a confirmed freeze or external CI success.
func RunPrepare(ctx context.Context, config, retained, request string, out io.Writer) error {
	if out == nil {
		return outcome.ErrOutcome
	}
	return WithService(ctx, config, retained, request, func(s *outcome.Service, e outcome.ExpectedFreeze) error {
		p, err := s.Prepare(ctx, e)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(struct {
			Unsigned  bool
			Candidate freeze.Candidate
		}{true, p.Details()})
	})
}

// RunFreeze prints only a confirmed immutable payload receipt after preflight
// and locked actual reassessment. Any uncertainty emits no receipt and no KMS.
func RunFreeze(ctx context.Context, config, retained, request string, out io.Writer) error {
	if out == nil {
		return outcome.ErrOutcome
	}
	return WithService(ctx, config, retained, request, func(s *outcome.Service, e outcome.ExpectedFreeze) error {
		p, err := s.Prepare(ctx, e)
		if err != nil {
			return err
		}
		r, err := s.Freeze(ctx, p)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(r)
	})
}

// RunRead needs only strict Controller DB bootstrap/current-store TLS scope.
// It recovers historical bytes after uncertain COMMIT/revocation, never approval.
func RunRead(ctx context.Context, config, attempt string, out io.Writer) error {
	var c base.Config
	data, err := read(config, 1<<20)
	if err != nil || out == nil || strictjson.Decode(data, &c, 1<<20) != nil || c.Version != "aprime-pod-process/v1" || c.Purpose != "controller" || c.WitnessPrivateKey != "" || c.Kubernetes.Endpoint != "" || c.Kubernetes.TLS != (securetls.Options{}) {
		return outcome.ErrOutcome
	}
	store, err := connect(ctx, c.Database, c.Scope.StoreID)
	if err != nil {
		return outcome.ErrOutcome
	}
	defer func() {
		close, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(close)
	}()
	stored, err := store.ReadFrozenPodOutcome(ctx, attempt)
	if err != nil {
		return outcome.ErrOutcome
	}
	return json.NewEncoder(out).Encode(struct {
		Historical bool
		Frozen     freeze.FrozenPayload
	}{true, stored})
}
