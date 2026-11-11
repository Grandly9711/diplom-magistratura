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
	match "pipeline-tool/internal/aprime/application/observationmatch"
)

// RunInspect reports the latest authenticated observation's explicit desired
// fields against a separately retained input. Controller receives no Witness
// signing or Kube credentials, and this path never writes a terminal verdict.
func RunInspect(ctx context.Context, configPath, expectedPath string, output io.Writer) error {
	return runInspect(ctx, configPath, expectedPath, output, false)
}

// RunInspectV2 selects only default-aware v2 Deployment/template inspection.
// It keeps the signed observation v1 byte contract and separate read-only
// Controller credentials. Output grants no Pod proof, finalization or KMS right.
func RunInspectV2(ctx context.Context, configPath, expectedPath string, output io.Writer) error {
	return runInspect(ctx, configPath, expectedPath, output, true)
}

func runInspect(ctx context.Context, configPath, expectedPath string, output io.Writer, v2 bool) error {
	cfg, err := readConfig(configPath)
	if err != nil || cfg.Purpose != "controller" || cfg.WitnessPrivateKey != "" || cfg.Kubernetes.Endpoint != "" || cfg.Kubernetes.TLS != (securetls.Options{}) {
		return errConfig
	}
	f, err := os.Open(expectedPath)
	if err != nil {
		return errConfig
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > 3<<20 {
		return errConfig
	}
	data, err := io.ReadAll(io.LimitReader(f, (3<<20)+1))
	var expected match.Expected
	if err != nil || strictjson.Decode(data, &expected, 3<<20) != nil {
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
	dbTLS, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		return errConfig
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: dbTLS})
	if err != nil {
		return err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(cleanup)
	}()
	constructor, projection := match.New, match.Projection(observationprojection.Codec{})
	if v2 {
		constructor, projection = match.NewV2, observationprojection.CodecV2{}
	}
	service, err := constructor(store, observationcrypto.Verifier{}, projection, cfg.Scope, trust)
	if err != nil {
		return err
	}
	result, err := service.Inspect(ctx, expected)
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(result)
}
