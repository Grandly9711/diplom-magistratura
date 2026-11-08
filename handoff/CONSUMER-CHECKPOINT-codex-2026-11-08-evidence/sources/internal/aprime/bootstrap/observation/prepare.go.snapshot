package observation

import (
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
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	outcome "pipeline-tool/internal/aprime/application/outcomepreparation"
)

// RunPrepare reads one qualified terminal proof using an explicit Controller
// certificate and external Witness trust. A separate retained request is required.
// Output is bounded unsigned Statement bytes plus digest, never CI success or a
// signing receipt. Missing, malformed or unverifiable inputs emit no output.
func RunPrepare(ctx context.Context, configPath, requestPath string, output io.Writer) error {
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
	var request outcome.Expected
	if err != nil || strictjson.Decode(data, &request, 3<<20) != nil {
		return errConfig
	}
	request.Context.Intent.Template = slices.Clone(request.Work.Template)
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
	service, err := outcome.New(store, observationcrypto.Verifier{}, observationprojection.Codec{}, outcomecodec.Codec{}, cfg.Scope, trust)
	if err != nil {
		return err
	}
	material, err := service.Prepare(ctx, request)
	if err != nil {
		return err
	}
	// RawMessage preserves the exact codec bytes in this reviewable wrapper.
	return json.NewEncoder(output).Encode(struct {
		Unsigned      bool            `json:"unsigned"`
		PayloadType   string          `json:"payloadType"`
		PredicateType string          `json:"predicateType"`
		Digest        string          `json:"digest"`
		Statement     json.RawMessage `json:"statement"`
	}{true, material.PayloadType, material.PredicateType, material.Digest, material.Statement})
}
