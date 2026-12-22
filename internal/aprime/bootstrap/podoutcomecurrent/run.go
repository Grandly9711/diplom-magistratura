// Package podoutcomecurrent composes mandatory external-floor fencing and fresh
// policy-head reads for v2 outcome consumption. It has no OperationStore, KMS,
// Kubernetes, private outcome/root key or offline/static-floor fallback.
package podoutcomecurrent

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	policy "pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/adapters/floorstore"
	"pipeline-tool/internal/aprime/adapters/policyheadstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/adapters/trustcheckpointfile"
	fence "pipeline-tool/internal/aprime/application/checkpointfence"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	public "pipeline-tool/internal/aprime/bootstrap/podoutcomeverify"
)

// Connection pins one explicit primary IP/LOGIN/mTLS capability. Ambient DSNs,
// passwords, discovery, failover and PG* settings are refused by the adapters.
type Connection struct {
	Address    string
	Port       uint16
	Name, User string
	TLS        securetls.Options
}

// Config selects only the explicit live v2 profile. Verification.Trust.AsOf must
// be zero. Floor and Head have distinct enrolled credentials/capabilities; only
// floor CAS writes are allowed, never operation-store/outcome/Kubernetes writes.
type Config struct {
	Version, CheckpointDirectory string
	Floor                        current.Floor
	Verification                 public.Config
	FloorAuthority               struct {
		ServiceID, IncarnationID string
		Database                 Connection
	}
	HeadAuthority struct {
		Pin      policy.HeadPin
		Database Connection
	}
}

// wallClock supplies local UTC time to the current Pod outcome service. The consumer uses
// this clock when evaluating whether its state and evidence are still current.
type wallClock struct{}

// Now samples the UTC time for a current Pod outcome decision.
func (wallClock) Now() time.Time { return time.Now().UTC() }

// headClock supplies the independent head client with a cancellable time source. It is
// wired at connection setup separately from the clock used for the consumer's checkpoint.
type headClock struct{}

// Now rejects a cancelled context before sampling local UTC time for a head read.
func (headClock) Now(ctx context.Context) (time.Time, error) {
	if err := ctx.Err(); err != nil {
		return time.Time{}, err
	}
	return time.Now().UTC(), nil
}

// activeHead reads the enrolled policy-head store for current Pod verification. Its pin
// fixes the service, incarnation, enrollment and policy and sets a minimum revision with
// the digest expected at that revision.
type activeHead struct {
	store *policyheadstore.Store
	pin   policy.HeadPin
}

// CurrentPodHead requires an active head matching every pinned identity. A head below the
// minimum revision, a different digest at that revision or a read failure yields
// ErrCurrent. The returned Pod head contains the revision and digest actually read.
func (a activeHead) CurrentPodHead(ctx context.Context) (pod.Head, error) {
	h, err := a.store.Current(ctx)
	p := a.pin
	if err != nil || !h.Active || h.ServiceID != p.ServiceID || h.IncarnationID != p.IncarnationID || h.EnrollmentID != p.EnrollmentID || h.PolicyID != p.PolicyID || h.Revision < p.MinimumRevision || h.Revision == p.MinimumRevision && h.Digest != p.MinimumDigest {
		return pod.Head{}, current.ErrCurrent
	}
	return pod.Head{ServiceID: h.ServiceID, IncarnationID: h.IncarnationID, EnrollmentID: h.EnrollmentID, PolicyID: h.PolicyID, Revision: h.Revision, Digest: h.Digest}, nil
}

func read(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, current.ErrCurrent
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > limit {
		return nil, current.ErrCurrent
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, current.ErrCurrent
	}
	return b, nil
}

// OpenConfig composes explicit already-decoded trusted configuration. Recovery
// opens a separately registered read-only floor identity; adoption needs no head
// service. Verification requires the live head reader and never falls back.
func OpenConfig(ctx context.Context, c Config, action string) (*current.PodService, *fence.Store, func(), error) {
	if c.Version != "aprime-pod-outcome-current/v2" || !c.Verification.Trust.AsOf.IsZero() || (action != "verify" && action != "adopt" && action != "recover") {
		return nil, nil, nil, current.ErrCurrent
	}
	p, trust, err := public.Wiring(c.Verification)
	if err != nil {
		return nil, nil, nil, err
	}
	local, err := trustcheckpointfile.Open(c.CheckpointDirectory)
	if err != nil {
		return nil, nil, nil, err
	}
	codec := trustcheckpointfile.Codec{}
	pin := fence.Pin{ServiceID: c.FloorAuthority.ServiceID, IncarnationID: c.FloorAuthority.IncarnationID, Minimum: c.Floor}
	d := c.FloorAuthority.Database
	tls, err := securetls.New(d.TLS)
	if err != nil {
		return nil, nil, nil, err
	}
	remote, err := floorstore.Connect(ctx, floorstore.Options{Address: d.Address, Port: d.Port, Database: d.Name, User: d.User, TLS: tls, Recovery: action == "recover"}, codec, pin)
	if err != nil {
		return nil, nil, nil, err
	}
	var head *policyheadstore.Store
	close := func() {
		cleanup, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		if head != nil {
			_ = head.Close(cleanup)
		}
		_ = remote.Close(cleanup)
	}
	store, err := fence.New(local, remote, codec, pin)
	if err != nil {
		close()
		return nil, nil, nil, err
	}
	ports := current.PodPorts{Store: store, Clock: wallClock{}, Codec: codec, Verify: p}
	if action == "verify" {
		d = c.HeadAuthority.Database
		tls, err = securetls.New(d.TLS)
		if err != nil {
			close()
			return nil, nil, nil, err
		}
		head, err = policyheadstore.Connect(ctx, policyheadstore.Options{Address: d.Address, Port: d.Port, Database: d.Name, User: d.User, TLS: tls, Clock: headClock{}}, c.HeadAuthority.Pin)
		if err != nil {
			close()
			return nil, nil, nil, err
		}
		ports.Head = activeHead{head, c.HeadAuthority.Pin}
	}
	s, err := current.NewPod(ports, current.PodConfig{Floor: c.Floor, Trust: trust})
	if err != nil {
		close()
		return nil, nil, nil, err
	}
	return s, store, close, nil
}

// Run performs verify/adopt/explicit recovery. JSON follows confirmed remote
// and local persistence. Administrative adoption/recovery is not CI success;
// only Verify returns an Outcome with CISuccess/CurrentTrust after all checks.
func Run(ctx context.Context, action, path, arg1, arg2 string, out io.Writer) (bool, error) {
	if out == nil {
		return false, current.ErrCurrent
	}
	b, err := read(path, 262144)
	var c Config
	if err != nil || strictjson.Decode(b, &c, 262144) != nil {
		return false, current.ErrCurrent
	}
	s, store, close, err := OpenConfig(ctx, c, action)
	if err != nil {
		return false, err
	}
	defer close()
	switch action {
	case "recover":
		r, err := store.Recover(ctx, s)
		if err != nil {
			return false, err
		}
		return true, json.NewEncoder(out).Encode(r)
	case "adopt":
		b, err := read(arg2, 65536)
		if err != nil {
			return false, err
		}
		r, err := s.Adopt(ctx, arg1, b)
		if err != nil {
			return false, err
		}
		return true, json.NewEncoder(out).Encode(r)
	case "verify":
		e, err := public.ReadExpected(arg1)
		if err != nil {
			return false, err
		}
		blob, err := public.ReadEnvelope(arg2)
		if err != nil {
			return false, err
		}
		r, err := s.Verify(ctx, e, blob)
		if err != nil {
			return false, err
		}
		if !r.Outcome.CISuccess || !r.Outcome.CurrentTrust {
			return false, current.ErrCurrent
		}
		return true, json.NewEncoder(out).Encode(r)
	}
	return false, current.ErrCurrent
}
