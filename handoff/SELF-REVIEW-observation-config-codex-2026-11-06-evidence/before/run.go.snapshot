// Package observation composes separate one-shot Witness and signature-check
// processes. All authority comes from an explicit bounded configuration file;
// ambient kubeconfig, service-account tokens, proxies and DB credentials are unused.
package observation

import (
	"bytes"
	"context"
	"crypto/ed25519"
	"encoding/json"
	"errors"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/kubeobserve"
	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	obs "pipeline-tool/internal/aprime/application/observation"
)

// Config is operator-controlled process configuration. Each process receives
// its own DB certificate; only Witness configuration carries a signing key and
// Kubernetes credentials. A challenge cannot alter any of these capabilities.
type Config struct {
	Purpose                               string
	Scope                                 obs.Scope
	TrustFile, TrustDigest, RootPublicKey string
	Database                              struct {
		Address    string
		Port       uint16
		Name, User string
		TLS        securetls.Options
	}
	Kubernetes struct {
		Endpoint string
		TLS      securetls.Options
	}
	WitnessPrivateKey string
}

var errConfig = errors.New("конфигурация ObservationWitness отклонена")

// Run executes exactly one collection or signature check and writes a small
// public result. It has no retry, outcome matching or finalization path. Failure
// returns an error; no private key, certificate or connection detail is printed.
func Run(ctx context.Context, purpose, path, id string, output io.Writer) error {
	cfg, err := readConfig(path)
	if err != nil {
		return err
	}
	if cfg.Purpose != purpose || (purpose != "witness" && purpose != "controller") {
		return errConfig
	}
	if purpose == "controller" && (cfg.WitnessPrivateKey != "" || cfg.Kubernetes.Endpoint != "" || cfg.Kubernetes.TLS != (securetls.Options{})) {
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
	var reader *kubeobserve.Reader
	var signer *observationcrypto.Signer
	if purpose == "witness" {
		reader, err = kubeobserve.New(cfg.Kubernetes.Endpoint, cfg.Kubernetes.TLS, cfg.Scope)
		if err != nil {
			return errConfig
		}
		key, e := observationcrypto.ReadPrivateKey(cfg.WitnessPrivateKey)
		if e != nil || !bytes.Equal(key.Public().(ed25519.PublicKey), trust.PublicKey) {
			return errConfig
		}
		signer, err = observationcrypto.NewSigner(trust.KeyID, key)
		if err != nil {
			return errConfig
		}
	}
	store, err := observationstore.Connect(ctx, observationstore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: dbTLS})
	if err != nil {
		return err
	}
	defer func() {
		closeCtx, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = store.Close(closeCtx)
	}()
	if purpose == "witness" {
		collector, e := obs.NewCollector(store, reader, signer, cfg.Scope, trust)
		if e != nil {
			return e
		}
		receipt, e := collector.Collect(ctx, id)
		if e != nil {
			return e
		}
		return json.NewEncoder(output).Encode(receipt)
	}
	checker, err := obs.NewChecker(store, observationcrypto.Verifier{}, cfg.Scope, trust)
	if err != nil {
		return err
	}
	status, err := checker.Check(ctx, id)
	if status != "" {
		if e := json.NewEncoder(output).Encode(struct {
			SignatureStatus string `json:"signatureStatus"`
		}{status}); e != nil {
			return e
		}
	}
	return err
}
func readConfig(path string) (Config, error) {
	var cfg Config
	f, err := os.Open(path)
	if err != nil {
		return cfg, errConfig
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > 65536 {
		return cfg, errConfig
	}
	data, err := io.ReadAll(io.LimitReader(f, 65537))
	if err != nil || len(data) > 65536 {
		return cfg, errConfig
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	if decoder.Decode(&cfg) != nil || decoder.Decode(new(any)) != io.EOF {
		return Config{}, errConfig
	}
	return cfg, nil
}
