// Package checkpointfence composes the online floor-fenced consumer. Only a
// separate floor DB mTLS credential is added to the public crypto/local-store
// wiring; no operation-store/KMS/Kubernetes/signing capability is present.
package checkpointfence

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/floorstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	offline "pipeline-tool/internal/aprime/application/outcomeverify"
	public "pipeline-tool/internal/aprime/bootstrap/outcomecurrent"
)

// Config is trusted operator wiring outside the rollbackable cache. The old
// Consumer.Floor is only an enrollment minimum; Authority is mandatory and always
// freshly consulted. Recovery must use its separately enrolled read-only LOGIN.
type Config struct {
	Consumer  public.Config
	Authority struct {
		ServiceID, IncarnationID string
		Database                 struct {
			Address    string
			Port       uint16
			Name, User string
			TLS        securetls.Options
		}
	}
}

// Open wires one required independent authority and the existing actual root
// verifiers. Caller closes the single connection. Any credential/authority error
// refuses, never opens an offline/static-floor fallback.
func Open(ctx context.Context, path string, recovery bool) (*current.Service, *fence.Store, func(), error) {
	b, err := file(path, 131072)
	var c Config
	if err != nil || strictjson.Decode(b, &c, 131072) != nil {
		return nil, nil, nil, fence.ErrFence
	}
	return OpenConfig(ctx, c, recovery)
}

// OpenConfig wires already strictly decoded trusted provisioning for composition
// roots such as delivery. It preserves the exact mandatory online floor/crypto/
// local persistence path; no candidate selects credentials, roots or recovery.
func OpenConfig(ctx context.Context, c Config, recovery bool) (*current.Service, *fence.Store, func(), error) {
	p, cfg, err := public.Wiring(c.Consumer)
	if err != nil {
		return nil, nil, nil, err
	}
	local, ok := p.Store.(fence.Local)
	if !ok {
		return nil, nil, nil, fence.ErrFence
	}
	codec := trustcheckpointfile.Codec{}
	pin := fence.Pin{ServiceID: c.Authority.ServiceID, IncarnationID: c.Authority.IncarnationID, Minimum: cfg.Floor}
	tls, err := securetls.New(c.Authority.Database.TLS)
	if err != nil {
		return nil, nil, nil, fence.ErrFence
	}
	d := c.Authority.Database
	remote, err := floorstore.Connect(ctx, floorstore.Options{Address: d.Address, Port: d.Port, Database: d.Name, User: d.User, TLS: tls, Recovery: recovery}, codec, pin)
	if err != nil {
		return nil, nil, nil, err
	}
	close := func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = remote.Close(c)
	}
	store, err := fence.New(local, remote, codec, pin)
	if err != nil {
		close()
		return nil, nil, nil, err
	}
	p.Store = store
	s, err := current.New(p, cfg)
	if err != nil {
		close()
		return nil, nil, nil, err
	}
	return s, store, close, nil
}

// Run executes one fenced verify/adopt or separately authenticated recovery.
// Output follows confirmed remote and local persistence. Verify's valid absence
// is not CI success; the CLI must return 3. No error emits a partial receipt.
func Run(ctx context.Context, action, configPath, arg1, arg2 string, out io.Writer) error {
	if action != "verify" && action != "adopt" && action != "recover" {
		return fence.ErrFence
	}
	s, store, close, err := Open(ctx, configPath, action == "recover")
	if err != nil {
		return err
	}
	defer close()
	switch action {
	case "recover":
		r, err := store.Recover(ctx, s)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(r)
	case "adopt":
		b, err := file(arg2, 65536)
		if err != nil {
			return err
		}
		r, err := s.Adopt(ctx, arg1, b)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(r)
	default:
		b, err := file(arg1, 3<<20)
		var e offline.Expected
		if err != nil || strictjson.Decode(b, &e, 3<<20) != nil {
			return fence.ErrFence
		}
		e.Context.Intent.Template = append([]byte(nil), e.Work.Template...)
		b, err = file(arg2, 2<<20)
		if err != nil {
			return err
		}
		r, err := s.Verify(ctx, e, b)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(r)
	}
}

func file(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, fence.ErrFence
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > limit {
		return nil, fence.ErrFence
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, fence.ErrFence
	}
	return b, nil
}
