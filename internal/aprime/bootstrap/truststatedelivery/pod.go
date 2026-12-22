package truststatedelivery

import (
	"context"
	"encoding/json"
	"io"

	"pipeline-tool/internal/aprime/adapters/i2proute"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
	fenced "pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
	"pipeline-tool/internal/aprime/plan"
)

// PodFetchConfig pins an explicit v2 consumer and one transport-only feed. The
// external purpose selects its original enrolled stream; response hints cannot
// select roots, profiles or floor credentials. There is no legacy fallback.
type PodFetchConfig struct {
	Version  string
	Consumer fenced.Config
	Feed     PodFeedConfig
}

// PodFeedConfig selects the only route a Pod trust-state reader may use. Empty Profile
// and direct mTLS use Address, Port and TLS. I2P and Tor use their own nested route and
// reader enrollment. [PodFeedConfig.Valid] checks for conflicting routes before queue
// access. [PodFeedConfig.Open] then captures the selected transport for the independently
// chosen stream.
type PodFeedConfig struct {
	Profile plan.TransportProfile
	Address string
	Port    uint16
	TLS     securetls.Options
	I2P     i2proute.Config `json:",omitzero"`
	Tor     TorFeedConfig   `json:",omitzero"`
}

// Valid checks the direct endpoint or the selected I2P or Tor route pin before
// the worker opens its queue. Credential files are read when the feed is opened.
func (c PodFeedConfig) Valid() bool {
	_, ok := c.validate()
	return ok
}

// validate also returns the parsed route that Open uses for a Tor feed.
func (c PodFeedConfig) validate() (torroute.Route, bool) {
	noDirect := c.Address == "" && c.Port == 0 && c.TLS == (securetls.Options{})
	hasI2P, hasTor := c.I2P != (i2proute.Config{}), c.Tor != (TorFeedConfig{})
	switch c.Profile {
	case "", plan.DirectMTLS:
		return torroute.Route{}, !hasI2P && !hasTor && truststatehttp.ValidEndpoint(c.Address, c.Port)
	case plan.I2PDestinationTLS:
		return torroute.Route{}, noDirect && !hasTor && c.I2P.ValidRoute()
	case plan.TorExitTLS:
		route, err := torroute.Parse(c.Tor.Endpoint, c.Tor.SOCKSAddress, c.Tor.TLS.ServerName, c.Tor.RouteDigest)
		return route, noDirect && !hasI2P && err == nil
	default:
		return torroute.Route{}, false
	}
}

// Open captures the selected feed route before a fetch. Mixed or substituted
// configuration fails closed. StreamID comes from the independent enrollment.
func (c PodFeedConfig) Open(streamID string) (*truststatehttp.Client, error) {
	route, ok := c.validate()
	if !ok {
		return nil, delivery.ErrDelivery
	}
	switch c.Profile {
	case plan.TorExitTLS:
		return c.Tor.open(route, streamID)
	case plan.I2PDestinationTLS:
		route, err := i2proute.Capture(c.I2P)
		if err != nil {
			return nil, delivery.ErrDelivery
		}
		return truststatehttp.NewI2PClient(route, streamID)
	default:
		tls, err := securetls.New(c.TLS)
		if err != nil {
			return nil, delivery.ErrDelivery
		}
		return truststatehttp.NewClient(truststatehttp.ClientOptions{Address: c.Address, Port: c.Port, StreamID: streamID, TLS: tls})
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
	source, err := c.Feed.Open(sid)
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
