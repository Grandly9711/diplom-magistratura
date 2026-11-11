package observation

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationprojection"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	selection "pipeline-tool/internal/aprime/application/observationselection"
)

// RunSelect prepares and records one nonterminal observed-absence proposal.
// Trusted Controller bootstrap and retained CAS/work request are separate. The
// process has no Witness/Kube key, terminal finalizer or outcome signer. Failed
// COMMIT prints no success acknowledgement and never retries an Effect.
func RunSelect(ctx context.Context, configPath, requestPath string, output io.Writer) error {
	cfg, err := readConfig(configPath)
	if err != nil || cfg.Purpose != "controller" || cfg.WitnessPrivateKey != "" || cfg.Kubernetes.Endpoint != "" || cfg.Kubernetes.TLS != (securetls.Options{}) {
		return errConfig
	}
	f, err := os.Open(requestPath)
	if err != nil {
		return errConfig
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > 3<<20 {
		return errConfig
	}
	data, err := io.ReadAll(io.LimitReader(f, (3<<20)+1))
	var request selection.Expected
	if err != nil || strictjson.Decode(data, &request, 3<<20) != nil {
		return errConfig
	}
	root, err := observationcrypto.ReadPublicKey(cfg.RootPublicKey)
	if err != nil {
		return errConfig
	}
	trust, err := observationcrypto.ReadTrust(ctx, cfg.TrustFile, cfg.TrustDigest, root)
	if err != nil {
		return errConfig
	}
	tls, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		return errConfig
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: tls})
	if err != nil {
		return err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(cleanup)
	}()
	service, err := selection.New(store, observationcrypto.Verifier{}, observationprojection.Codec{}, cfg.Scope, trust)
	if err != nil {
		return err
	}
	proposal, err := service.Prepare(ctx, request)
	if err != nil {
		return err
	}
	receipt, err := service.Record(ctx, proposal)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(receipt)
}
