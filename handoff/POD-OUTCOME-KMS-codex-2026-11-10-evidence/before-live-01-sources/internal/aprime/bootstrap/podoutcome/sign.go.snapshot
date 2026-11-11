package podoutcome

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/outcomekms"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
	outcome "pipeline-tool/internal/aprime/application/podoutcome"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
	"time"
)

// SignConfig composes the public v2 freeze bootstrap with an independently
// provisioned OpenBao identity/token and exact immutable key/version. Nothing
// is selected from a candidate payload, DB label or ambient credential chain.
type SignConfig struct {
	Version, FreezeFile string
	KMS                 struct {
		Endpoint, ServerID, Mount, Key, TokenFile string
		Version                                   int64
		TLS                                       securetls.Options
	}
}

// WithSigner builds a v2-only signer without contacting its provider. Actual
// proof/authority checks run before marker COMMIT and at each future use. The
// synchronous callback closes all explicit DB/head connections on return.
func WithSigner(ctx context.Context, config, retained, request string, use func(*signing.PodService, signing.PodExpected) error) error {
	var cfg SignConfig
	data, err := read(config, 65536)
	if err != nil || use == nil || strictjson.Decode(data, &cfg, 65536) != nil || cfg.Version != "aprime-pod-outcome-sign/v2" {
		return signing.ErrSigning
	}
	stat, err := os.Stat(cfg.KMS.TokenFile)
	if err != nil || !stat.Mode().IsRegular() || stat.Mode().Perm()&0077 != 0 {
		return signing.ErrSigning
	}
	token, err := read(cfg.KMS.TokenFile, 4096)
	if err != nil {
		return signing.ErrSigning
	}
	tls, err := securetls.New(cfg.KMS.TLS)
	if err != nil {
		return signing.ErrSigning
	}
	kms, err := outcomekms.New(outcomekms.Options{Endpoint: cfg.KMS.Endpoint, ServerID: cfg.KMS.ServerID, Mount: cfg.KMS.Mount, Key: cfg.KMS.Key, Version: cfg.KMS.Version, TLS: tls, Token: token})
	if err != nil {
		return err
	}
	var fc Config
	data, err = read(cfg.FreezeFile, 65536)
	if err != nil || strictjson.Decode(data, &fc, 65536) != nil {
		return signing.ErrSigning
	}
	var pc base.Config
	data, err = read(fc.ObservationFile, 1<<20)
	if err != nil || strictjson.Decode(data, &pc, 1<<20) != nil {
		return signing.ErrSigning
	}
	return WithService(ctx, cfg.FreezeFile, retained, request, func(checks *outcome.Service, e outcome.ExpectedFreeze) error {
		tls, err := securetls.New(pc.Database.TLS)
		if err != nil {
			return signing.ErrSigning
		}
		store, err := observationstore.ConnectPodSigning(ctx, observationstore.Options{Address: pc.Database.Address, Port: pc.Database.Port, Database: pc.Database.Name, User: pc.Database.User, TLS: tls}, e.Outcome.Pod.Work.StoreID)
		if err != nil {
			return err
		}
		defer func() {
			close, cancel := context.WithTimeout(context.Background(), time.Second)
			defer cancel()
			_ = store.Close(close)
		}()
		s, err := signing.NewPod(store, checks, outcomecrypto.PodVerifier{}, kms, fc.Authority.Anchor.AuthorityID)
		if err != nil {
			return err
		}
		return use(s, e)
	})
}

// RunSign prints only an actual exact-byte verified v2 envelope after acceptance
// COMMIT. Uncertain marker/provider/acceptance returns no result and no automatic
// retry. External CI must independently check the complete v2 proof and context.
func RunSign(ctx context.Context, config, retained, request string, out io.Writer) error {
	if out == nil {
		return signing.ErrSigning
	}
	return WithSigner(ctx, config, retained, request, func(s *signing.PodService, e signing.PodExpected) error {
		r, err := s.Sign(ctx, e)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(r)
	})
}

// RunAttestationRead uses only the explicit signer DB bootstrap to recover exact
// historical envelope bytes after uncertain acceptance COMMIT or revocation.
// Historical data grants no current crypto assurance, KMS contact or CI success.
func RunAttestationRead(ctx context.Context, config, attempt string, out io.Writer) error {
	var pc base.Config
	data, err := read(config, 1<<20)
	if err != nil || out == nil || strictjson.Decode(data, &pc, 1<<20) != nil || pc.Version != "aprime-pod-process/v1" || pc.Purpose != "controller" || pc.WitnessPrivateKey != "" || pc.Kubernetes.Endpoint != "" || pc.Kubernetes.TLS != (securetls.Options{}) {
		return signing.ErrSigning
	}
	tls, err := securetls.New(pc.Database.TLS)
	if err != nil {
		return err
	}
	store, err := observationstore.ConnectPodSigning(ctx, observationstore.Options{Address: pc.Database.Address, Port: pc.Database.Port, Database: pc.Database.Name, User: pc.Database.User, TLS: tls}, pc.Scope.StoreID)
	if err != nil {
		return err
	}
	defer func() {
		close, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(close)
	}()
	result, err := store.ReadPodOutcomeAttestation(ctx, attempt)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(struct {
		Historical  bool
		Attestation signing.Result
	}{true, result})
}
