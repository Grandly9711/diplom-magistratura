// Package truststatedelivery wires separate public feed serving and one-shot
// consumer delivery. Neither component receives publisher signing/producer/KMS/
// Kubernetes keys; only the fetcher has its scoped floor writer credential.
package truststatedelivery

import (
	"context"
	"encoding/json"
	"io"
	"os"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/truststatefile"
	"pipeline-tool/internal/aprime/adapters/truststatehttp"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	delivery "pipeline-tool/internal/aprime/application/truststatedelivery"
	fenced "pipeline-tool/internal/aprime/bootstrap/checkpointfence"
)

// FetchConfig independently pins floor/cache/roots and a transport-only reader.
// The purpose argument selects the enrolled snapshot ID, not a body/URL field.
type FetchConfig struct {
	Consumer fenced.Config
	Feed     struct {
		Address string
		Port    uint16
		TLS     securetls.Options
	}
}

// ServeConfig fixes a read-only publisher stream and separate transport identity.
// Directory must contain only public head/lock, never root or store credentials.
// Readiness means bound listener, not freshness, valid crypto or completed delivery.
type ServeConfig struct {
	Address                         string
	Port, AuthorityPort             uint16
	ServerName, StreamID, Directory string
	TLS                             securetls.ServerOptions
}

// Fetch ingests one full pinned HTTPS snapshot into actual fenced adoption.
// Only a confirmed durable admin receipt is emitted; error/uncertainty has no
// fallback/output/retry. Exit 0 is not an outcome verification or CI permit.
func Fetch(ctx context.Context, path, purpose string, out io.Writer) error {
	if purpose != current.Outcome && purpose != current.Witness {
		return delivery.ErrDelivery
	}
	b, err := file(path, 262144)
	var c FetchConfig
	if err != nil || strictjson.Decode(b, &c, 262144) != nil {
		return delivery.ErrDelivery
	}
	sid := c.Consumer.Consumer.Outcome.State.SnapshotID
	if purpose == current.Witness {
		sid = c.Consumer.Consumer.Witness.State.SnapshotID
	}
	tls, err := securetls.New(c.Feed.TLS)
	if err != nil {
		return delivery.ErrDelivery
	}
	source, err := truststatehttp.NewClient(truststatehttp.ClientOptions{Address: c.Feed.Address, Port: c.Feed.Port, StreamID: sid, TLS: tls})
	if err != nil {
		return delivery.ErrDelivery
	}
	adopter, _, close, err := fenced.OpenConfig(ctx, c.Consumer, false)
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

// ReadServeConfig loads the bounded, exact-schema feed config. It returns
// no config on failure and opens neither credential files nor listeners.
func ReadServeConfig(path string) (ServeConfig, error) {
	b, err := file(path, 65536)
	var c ServeConfig
	if err != nil || strictjson.Decode(b, &c, 65536) != nil {
		return ServeConfig{}, delivery.ErrDelivery
	}
	return c, nil
}

// Serve exposes one public file stream until cancellation. It mounts no publisher
// private authority. The ready record only confirms bind/config; each GET reads
// a bounded public head, and clients must authenticate actual root signatures.
func Serve(ctx context.Context, path string, out io.Writer) error {
	c, err := ReadServeConfig(path)
	if err != nil {
		return err
	}
	reader, err := truststatefile.Open(c.Directory)
	if err != nil {
		return delivery.ErrDelivery
	}
	tls, err := securetls.Server(c.TLS)
	if err != nil {
		return delivery.ErrDelivery
	}
	server, err := truststatehttp.OpenServer(truststatehttp.ServerOptions{Address: c.Address, Port: c.Port, AuthorityPort: c.AuthorityPort, ServerName: c.ServerName, StreamID: c.StreamID, TLS: tls}, reader)
	if err != nil {
		return delivery.ErrDelivery
	}
	defer server.Close()
	if json.NewEncoder(out).Encode(struct{ Stage, StreamID string }{"listening", c.StreamID}) != nil {
		return delivery.ErrDelivery
	}
	return server.Serve(ctx)
}
func file(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, delivery.ErrDelivery
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() > limit {
		return nil, delivery.ErrDelivery
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, delivery.ErrDelivery
	}
	return b, nil
}
