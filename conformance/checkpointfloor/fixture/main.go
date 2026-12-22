// floor-fixture pauses only AFTER real authority COMMIT and before local fsync.
// It composes real crypto/local/PG adapters with owned scoped credentials; no
// production pause hook or serialized clearance exists.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/floorstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	bootstrap "pipeline-tool/internal/aprime/bootstrap/checkpointfence"
	public "pipeline-tool/internal/aprime/bootstrap/outcomecurrent"
)

// authority wraps the real checkpoint-floor authority and exposes the interval after a
// successful remote advance to the test controller. The child waits there so the harness
// can exercise recovery with a durable remote floor.
type authority struct{ fence.Authority }

// Advance forwards the update, emits the remote-committed stage only on success and waits
// for the harness continuation. A missing continuation returns an error even though the
// remote update has already succeeded.
func (a authority) Advance(ctx context.Context, f current.Floor, h current.Head) (fence.Record, error) {
	r, e := a.Authority.Advance(ctx, f, h)
	if e != nil {
		return fence.Record{}, e
	}
	if e = json.NewEncoder(os.Stdout).Encode(struct{ Stage string }{"remote-committed"}); e != nil {
		return fence.Record{}, e
	}
	var text string
	if _, e = fmt.Fscanln(os.Stdin, &text); e != nil || text != "continue" {
		return fence.Record{}, fmt.Errorf("fixture continuation absent")
	}
	return r, nil
}
func run() error {
	if len(os.Args) != 4 {
		return fmt.Errorf("fixture needs config purpose bundle")
	}
	ctx, cancel := context.WithTimeout(context.Background(), 40*time.Second)
	defer cancel()
	b, e := os.ReadFile(os.Args[1])
	var c bootstrap.Config
	if e != nil || strictjson.Decode(b, &c, 131072) != nil {
		return fmt.Errorf("fixture config")
	}
	p, cfg, e := public.Wiring(c.Consumer)
	if e != nil {
		return e
	}
	local, ok := p.Store.(fence.Local)
	if !ok {
		return fence.ErrFence
	}
	d := c.Authority.Database
	tls, e := securetls.New(d.TLS)
	if e != nil {
		return e
	}
	pin := fence.Pin{ServiceID: c.Authority.ServiceID, IncarnationID: c.Authority.IncarnationID, Minimum: cfg.Floor}
	codec := trustcheckpointfile.Codec{}
	remote, e := floorstore.Connect(ctx, floorstore.Options{Address: d.Address, Port: d.Port, Database: d.Name, User: d.User, TLS: tls}, codec, pin)
	if e != nil {
		return e
	}
	defer remote.Close(context.Background())
	store, e := fence.New(local, authority{remote}, codec, pin)
	if e != nil {
		return e
	}
	p.Store = store
	s, e := current.New(p, cfg)
	if e != nil {
		return e
	}
	b, e = os.ReadFile(os.Args[3])
	if e != nil {
		return e
	}
	r, e := s.Adopt(ctx, os.Args[2], b)
	if e != nil {
		return e
	}
	return json.NewEncoder(os.Stdout).Encode(r)
}
func main() {
	if e := run(); e != nil {
		fmt.Fprintln(os.Stderr, e)
		os.Exit(1)
	}
}
