package observation

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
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
)

// FreezeConfig composes separate public Witness and outcome policy roots with
// Controller-only DB access. Anchor and exact authority envelope digest come
// from operator configuration outside the candidate database/payload.
type FreezeConfig struct {
	Observation Config
	Authority   struct {
		File, RootPublicKey string
		Anchor              freeze.Anchor
	}
}

func boundedFile(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, errConfig
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > limit {
		return nil, errConfig
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, errConfig
	}
	return b, nil
}

// FreezeService opens explicit trusted bootstrap and one Controller connection.
// Conformance drivers may retain its opaque proposal in memory; production has
// no pause hook, Kube credentials, outcome private key, KMS or signer capability.
func FreezeService(ctx context.Context, configPath, requestPath string) (*freeze.Service, freeze.Expected, func(), error) {
	var cfg FreezeConfig
	b, err := boundedFile(configPath, 65536)
	if err != nil || strictjson.Decode(b, &cfg, 65536) != nil {
		return nil, freeze.Expected{}, nil, errConfig
	}
	b, err = boundedFile(requestPath, 3<<20)
	var request freeze.Expected
	if err != nil || strictjson.Decode(b, &request, 3<<20) != nil {
		return nil, freeze.Expected{}, nil, errConfig
	}
	request.Outcome.Context.Intent.Template = slices.Clone(request.Outcome.Work.Template)
	_, service, close, err := openFrozen(ctx, cfg)
	if err != nil {
		return nil, freeze.Expected{}, nil, err
	}
	return service, request, close, nil
}

// openFrozen shares only public proof/authority bootstrap and DB transport;
// outcome signing adds its separate provider token/TLS capability explicitly.
func openFrozen(ctx context.Context, cfg FreezeConfig) (*observationstore.Store, *freeze.Service, func(), error) {
	o := cfg.Observation
	if o.Purpose != "controller" || o.WitnessPrivateKey != "" || o.Kubernetes.Endpoint != "" || o.Kubernetes.TLS != (securetls.Options{}) {
		return nil, nil, nil, errConfig
	}
	witnessRoot, err := observationcrypto.ReadPublicKey(o.RootPublicKey)
	if err != nil {
		return nil, nil, nil, errConfig
	}
	trust, err := observationcrypto.ReadTrust(ctx, o.TrustFile, o.TrustDigest, witnessRoot)
	if err != nil {
		return nil, nil, nil, errConfig
	}
	root, err := observationcrypto.ReadPublicKey(cfg.Authority.RootPublicKey)
	if err != nil || bytes.Equal(root, witnessRoot) || bytes.Equal(root, trust.PublicKey) {
		return nil, nil, nil, errConfig
	}
	anchor := cfg.Authority.Anchor
	anchor.RootPublicKey = slices.Clone(root)
	if outcomecrypto.Digest(root) != anchor.RootKeyDigest {
		return nil, nil, nil, errConfig
	}
	envelope, err := boundedFile(cfg.Authority.File, 16384)
	if err != nil || outcomecrypto.Digest(envelope) != anchor.BundleDigest {
		return nil, nil, nil, errConfig
	}
	tls, err := securetls.New(o.Database.TLS)
	if err != nil {
		return nil, nil, nil, errConfig
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{Address: o.Database.Address, Port: o.Database.Port, Database: o.Database.Name, User: o.Database.User, TLS: tls})
	if err != nil {
		return nil, nil, nil, err
	}
	close := func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(cleanup)
	}
	service, err := freeze.New(store, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, outcomecodec.Codec{}, outcomecrypto.Verifier{}, o.Scope, trust, anchor, envelope)
	if err != nil {
		close()
		return nil, nil, nil, err
	}
	return store, service, close, nil
}

// RunFreeze confirms exact payload COMMIT only after preflight and locked actual
// root/Witness/CI verification. Error prints no receipt and never calls a KMS.
func RunFreeze(ctx context.Context, configPath, requestPath string, output io.Writer) error {
	service, request, close, err := FreezeService(ctx, configPath, requestPath)
	if err != nil {
		return err
	}
	defer close()
	proposal, err := service.Prepare(ctx, request)
	if err != nil {
		return err
	}
	receipt, err := service.Commit(ctx, proposal)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(receipt)
}
