// Package truststatepublish composes a separate operator one-shot publisher.
// Only its explicit domain root file, publisher DB mTLS and public enrollment are
// wired. It has no Controller/Witness/Kubernetes/outcome KMS credentials or ports.
package truststatepublish

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/truststatecrypto"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// Config is explicit operator provisioning for exactly one stream/purpose. Root
// private custody belongs only to this process; the output directory must already
// contain an independently provisioned baseline and revision floor.
type Config struct {
	Anchor                                                                       offline.StateAnchor
	AuthorityID                                                                  string
	RootPublicKey, RootPrivateKey, BaselineFile, DelegationFile, OutputDirectory string
	Database                                                                     struct {
		Address    string
		Port       uint16
		Name, User string
		TLS        securetls.Options
	}
}

// PodConfig is a separately selected v2 publisher. Publisher retains the generic
// KeyState pins/file schema; Version must be aprime-pod-trust-state-publish/v2.
// Legacy configs cannot select this path implicitly from candidate bytes.
type PodConfig struct {
	Version   string
	Publisher Config
}

// RunPod publishes one v2 SecurityOperator deny through 029's isolated SQL
// enrollment. Its root-file custody and confirmed-commit rules match Run.
// Failure emits no metadata; success is administrative publication only.
func RunPod(ctx context.Context, path string, output io.Writer) error {
	data, err := read(path, 65536)
	var c PodConfig
	if err != nil || strictjson.Decode(data, &c, 65536) != nil || c.Version != "aprime-pod-trust-state-publish/v2" {
		return pub.ErrPublication
	}
	return RunPodConfig(ctx, c, output)
}

// RunPodConfig reopens the explicit v2 one-shot protocol from already decoded
// operator config. A bounded publisher supervisor uses it for exact replay with
// a fresh connection after uncertainty; it has no consumer/floor capability.
// Only a confirmed publication is encoded, using the same rules as RunPod.
func RunPodConfig(ctx context.Context, c PodConfig, output io.Writer) error {
	if c.Version != "aprime-pod-trust-state-publish/v2" {
		return pub.ErrPublication
	}
	return run(ctx, c.Publisher, output, true, nil)
}

// RunPodEvent executes one attempt for a claimed v2 outbox event. It checks the
// job pin under the existing source locks at every publication phase.
func RunPodEvent(ctx context.Context, c PodConfig, event pub.Event, output io.Writer) error {
	if c.Version != "aprime-pod-trust-state-publish/v2" || !event.Valid() ||
		event.SnapshotID != c.Publisher.Anchor.SnapshotID || ctx.Err() != nil {
		return pub.ErrPublication
	}
	return run(ctx, c.Publisher, output, true, &event)
}

// Run publishes one current deny event and emits public delivery metadata only
// after confirmed freeze/accept/delivery commits and file durability. It does not
// retry or print credentials; any error emits nothing and requires explicit replay.
func Run(ctx context.Context, path string, output io.Writer) error {
	data, err := read(path, 65536)
	var cfg Config
	if err != nil || strictjson.Decode(data, &cfg, 65536) != nil {
		return pub.ErrPublication
	}
	return run(ctx, cfg, output, false, nil)
}

func run(ctx context.Context, cfg Config, output io.Writer, pod bool, event *pub.Event) error {
	if output == nil {
		return pub.ErrPublication
	}
	root, err := observationcrypto.ReadPublicKey(cfg.RootPublicKey)
	if err != nil || privateFile(cfg.RootPrivateKey) != nil {
		return pub.ErrPublication
	}
	key, err := observationcrypto.ReadPrivateKey(cfg.RootPrivateKey)
	if err != nil {
		return pub.ErrPublication
	}
	signer, err := truststatecrypto.NewSigner(key, root, cfg.Anchor.RootKeyDigest)
	if err != nil {
		return err
	}
	cfg.Anchor.RootPublicKey = root
	baseline, err := read(cfg.BaselineFile, 16384)
	if err != nil {
		return err
	}
	delegation, err := read(cfg.DelegationFile, 16384)
	if err != nil {
		return err
	}
	var sink *truststatefile.File
	if pod && cfg.Anchor.Purpose == "observation_witness" {
		sink, err = truststatefile.OpenWitnessPublisher(cfg.OutputDirectory, cfg.Anchor.RootNotAfter)
	} else {
		sink, err = truststatefile.Open(cfg.OutputDirectory)
	}
	if err != nil {
		return err
	}
	tls, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		return pub.ErrPublication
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
	ports := pub.Ports{Store: store, Codec: truststatecrypto.Codec{}, Signer: signer, Sink: sink, States: outcomecrypto.Verifier{}, Authority: outcomecrypto.Verifier{}, Witness: observationcrypto.Verifier{}}
	constructor := pub.New
	if pod {
		ports.Store = &observationstore.PodTrustState{Store: store}
		ports.Authority = outcomecrypto.PodVerifier{}
		constructor = pub.NewPod
	}
	s, err := constructor(ports, pub.Config{Anchor: cfg.Anchor, AuthorityID: cfg.AuthorityID, BaselineEnvelope: baseline, Delegation: delegation})
	if err != nil {
		return err
	}
	var result pub.Publication
	if event == nil {
		result, err = s.Publish(ctx)
	} else {
		result, err = s.PublishEvent(ctx, *event)
	}
	if err != nil {
		return err
	}
	return json.NewEncoder(output).Encode(result)
}

func read(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, pub.ErrPublication
	}
	defer f.Close()
	st, err := f.Stat()
	if err != nil || !st.Mode().IsRegular() || st.Size() > limit {
		return nil, pub.ErrPublication
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, pub.ErrPublication
	}
	return b, nil
}
