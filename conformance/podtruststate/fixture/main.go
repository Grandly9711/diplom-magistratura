// v2-trust-state-fixture pauses the real service after exact local signing or
// inside locked file installation. Only owned lab credentials are loaded; this
// is not a production pause hook or an alternate publication protocol.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/truststatecrypto"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/truststatepublish"
)

// signer wraps the Pod witness or outcome trust-state signing port. At the selected stage
// the fixture exposes the interval after signing and before the publisher continues
// processing the bytes.
type signer struct {
	pub.Signer
	stage string
}

// SignState delegates to the actual signer and optionally pauses after a successful
// signature. This lets the harness distinguish completion of signing from a later
// confirmed installation.
func (s signer) SignState(ctx context.Context, p []byte) ([]byte, error) {
	b, e := s.Signer.SignState(ctx, p)
	if e == nil && s.stage == "signed" {
		e = pause(s.stage)
	}
	return b, e
}

// sink wraps the publication destination for the Pod witness or outcome fixture. Its
// optional delivery-stage pause makes an already installed publication observable before
// the calling process acknowledges it.
type sink struct {
	pub.Sink
	stage string
}

// Install forwards the publication to the underlying sink and pauses at the delivery
// stage only after installation succeeds. A sink failure is propagated immediately.
func (s sink) Install(ctx context.Context, p pub.Publication) error {
	if e := s.Sink.Install(ctx, p); e != nil {
		return e
	}
	if s.stage == "delivery" {
		return pause(s.stage)
	}
	return nil
}
func pause(stage string) error {
	if e := json.NewEncoder(os.Stdout).Encode(struct{ Stage string }{stage}); e != nil {
		return e
	}
	var text string
	if _, e := fmt.Fscanln(os.Stdin, &text); e != nil || text != "continue" {
		return fmt.Errorf("fixture continuation absent")
	}
	return nil
}
func run() error {
	if len(os.Args) != 3 {
		return fmt.Errorf("fixture needs config stage")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	b, e := os.ReadFile(os.Args[1])
	var outer bootstrap.PodConfig
	if e != nil || strictjson.Decode(b, &outer, 65536) != nil || outer.Version != "aprime-pod-trust-state-publish/v2" {
		return fmt.Errorf("fixture config")
	}
	c := outer.Publisher
	root, e := observationcrypto.ReadPublicKey(c.RootPublicKey)
	if e != nil {
		return e
	}
	key, e := observationcrypto.ReadPrivateKey(c.RootPrivateKey)
	if e != nil {
		return e
	}
	local, e := truststatecrypto.NewSigner(key, root, c.Anchor.RootKeyDigest)
	if e != nil {
		return e
	}
	c.Anchor.RootPublicKey = root
	baseline, e := os.ReadFile(c.BaselineFile)
	if e != nil {
		return e
	}
	delegation, e := os.ReadFile(c.DelegationFile)
	if e != nil {
		return e
	}
	file, e := truststatefile.Open(c.OutputDirectory)
	if e != nil {
		return e
	}
	tls, e := securetls.New(c.Database.TLS)
	if e != nil {
		return e
	}
	store, e := observationstore.Connect(ctx, observationstore.Options{Address: c.Database.Address, Port: c.Database.Port, Database: c.Database.Name, User: c.Database.User, TLS: tls})
	if e != nil {
		return e
	}
	defer store.Close(context.Background())
	s, e := pub.NewPod(pub.Ports{Store: &observationstore.PodTrustState{Store: store}, Codec: truststatecrypto.Codec{}, Signer: signer{local, os.Args[2]}, Sink: sink{file, os.Args[2]}, States: outcomecrypto.Verifier{}, Authority: outcomecrypto.PodVerifier{}, Witness: observationcrypto.Verifier{}}, pub.Config{Anchor: c.Anchor, AuthorityID: c.AuthorityID, BaselineEnvelope: baseline, Delegation: delegation})
	if e != nil {
		return e
	}
	p, e := s.Publish(ctx)
	if e != nil {
		return e
	}
	return json.NewEncoder(os.Stdout).Encode(p)
}
func main() {
	if e := run(); e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
