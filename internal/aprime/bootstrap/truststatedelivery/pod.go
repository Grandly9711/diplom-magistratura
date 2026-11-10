package truststatedelivery

import (
	"context"
	"encoding/json"
	"io"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
	fenced "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
)

// PodFetchConfig pins an explicit v2 consumer and one transport-only feed. The
// external purpose selects its original enrolled stream; response hints cannot
// select roots, profiles or floor credentials. There is no legacy fallback.
type PodFetchConfig struct {
	Version  string
	Consumer fenced.Config
	Feed     struct {
		Address string
		Port    uint16
		TLS     securetls.Options
	}
}

// FetchPod performs one pinned mTLS transfer and actual v2 fenced adoption.
// It opens only floor writer authority, without policy-head/OperationStore/KMS
// connections. Uncertainty returns no receipt; recovery is an explicit command.
func FetchPod(ctx context.Context, path, purpose string, out io.Writer) error {
	if out == nil || (purpose != current.Outcome && purpose != current.Witness) {
		return delivery.ErrDelivery
	}
	b, err := file(path, 262144)
	var c PodFetchConfig
	if err != nil || strictjson.Decode(b, &c, 262144) != nil || c.Version != "aprime-pod-trust-state-fetch/v2" {
		return delivery.ErrDelivery
	}
	sid := c.Consumer.Verification.Trust.Outcome.State.SnapshotID
	if purpose == current.Witness {
		sid = c.Consumer.Verification.Trust.Witness.State.SnapshotID
	}
	tls, err := securetls.New(c.Feed.TLS)
	if err != nil {
		return delivery.ErrDelivery
	}
	source, err := truststatehttp.NewClient(truststatehttp.ClientOptions{Address: c.Feed.Address, Port: c.Feed.Port, StreamID: sid, TLS: tls})
	if err != nil {
		return delivery.ErrDelivery
	}
	adopter, _, close, err := fenced.OpenConfig(ctx, c.Consumer, "adopt")
	if err != nil {
		return delivery.ErrDelivery
	}
	defer close()
	s, err := delivery.New(source, adopter, purpose)
	if err != nil {
		return delivery.ErrDelivery
	}
	r, err := s.Fetch(ctx)
	if err != nil {
		return delivery.ErrDelivery
	}
	return json.NewEncoder(out).Encode(r)
}
