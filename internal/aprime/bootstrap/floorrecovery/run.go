// Package floorrecovery wires public historical export/plan validation and a
// separate scoped restore process. It never opens a consumer cache, signing key,
// producer store, KMS or Kubernetes credential. No result is CI clearance.
package floorrecovery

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
	recovery "pipeline-tool/internal/aprime/application/floorrecovery"
	current "pipeline-tool/internal/aprime/application/outcomecurrent"
	fenced "pipeline-tool/internal/aprime/bootstrap/checkpointfence"
	public "pipeline-tool/internal/aprime/bootstrap/outcomecurrent"
)

// Database is explicit transport/operator provisioning. Root public verification
// is independent of this scoped restore mTLS key and owner-provisioned SQL permit.
type Database struct {
	Address    string
	Port       uint16
	Name, User string
	TLS        securetls.Options
}

// Enrollment pins one EXACT retained head, original public roots and fresh LOGIN
// names. Consumer.CheckpointDirectory must be empty: this tool opens no cache.
type Enrollment struct {
	Consumer         public.Config
	Writer, Recovery string
}

// Config fixes complete quiescent roster/external floors and a fresh incarnation.
// It must survive independently of the restored DB/cache. The candidate cannot
// choose these pins; losing them requires a different operator protocol.
type Config struct {
	ServiceID, PreviousIncarnationID, NextIncarnationID string
	Enrollments                                         []Enrollment
	Database                                            Database
}

// Retained is a strict versioned public transport assembled from read-only
// exports. Its records are untrusted until exact external floors and actual
// roots match; the frame supplies no identity, completeness or latest authority.
type Retained struct {
	Version string
	Records []fence.Record
}

// codec combines the checkpoint file format with a bounded encoding of an operator
// recovery plan. Preparation and application can reproduce and compare the exact plan
// bytes before acting on a permit.
type codec struct{ trustcheckpointfile.Codec }

// EncodePlan serializes a recovery plan to JSON. Encoding failure or a result larger than
// two mebibytes returns ErrRecovery and no bytes for hashing or installation.
func (codec) EncodePlan(p recovery.Plan) ([]byte, error) {
	b, err := json.Marshal(p)
	if err != nil || len(b) > 2<<20 {
		return nil, recovery.ErrRecovery
	}
	return b, nil
}

// unavailableStore confines the verifier used during recovery preparation to its
// evaluation capabilities. A path that tries to update the consumer floor will receive a
// recovery error.
type unavailableStore struct{}

// Update rejects every attempted floor update without invoking the callback. The recovery
// verifier cannot use its consumer service to change local state during this check.
func (unavailableStore) Update(context.Context, func(context.Context, current.Head) (current.Head, error)) (current.Head, error) {
	return current.Head{}, recovery.ErrRecovery
}
func validator(c public.Config) (*current.Service, error) {
	p, cfg, err := public.Validation(c)
	if err != nil {
		return nil, recovery.ErrRecovery
	}
	p.Store = unavailableStore{}
	return current.New(p, cfg)
}

// Capture exports one freshly read exact public head using a read-only floor
// identity and actual roots. It reconfirms remote bytes after verification. The
// operator quiesces all writers and independently retains a complete roster;
// this single export is not a claim of backup freshness or global latest state.
func Capture(ctx context.Context, path string, out io.Writer) error {
	b, err := file(path, 131072)
	var c fenced.Config
	if err != nil || strictjson.Decode(b, &c, 131072) != nil {
		return recovery.ErrRecovery
	}
	v, err := validator(c.Consumer)
	if err != nil {
		return recovery.ErrRecovery
	}
	tls, err := securetls.New(c.Authority.Database.TLS)
	if err != nil {
		return recovery.ErrRecovery
	}
	d := c.Authority.Database
	pin := fence.Pin{ServiceID: c.Authority.ServiceID, IncarnationID: c.Authority.IncarnationID, Minimum: c.Consumer.Floor}
	remote, err := floorstore.Connect(ctx, floorstore.Options{Address: d.Address, Port: d.Port, Database: d.Name, User: d.User, TLS: tls, Recovery: true}, codec{}, pin)
	if err != nil {
		return recovery.ErrRecovery
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = remote.Close(c)
	}()
	r, err := remote.Read(ctx)
	if err != nil {
		return recovery.ErrRecovery
	}
	receipt, err := v.InspectCheckpoint(ctx, r.Head)
	if err != nil || receipt.Floor != r.Floor {
		return recovery.ErrRecovery
	}
	again, err := remote.Read(ctx)
	if err != nil || again.ServiceID != r.ServiceID || again.IncarnationID != r.IncarnationID || again.Floor != r.Floor || ctx.Err() != nil {
		return recovery.ErrRecovery
	}
	if receipt, err = v.InspectCheckpoint(ctx, again.Head); err != nil || receipt.Floor != r.Floor {
		return recovery.ErrRecovery
	}
	return json.NewEncoder(out).Encode(r)
}

// Run prepares a complete actual-root-verified plan or installs/confirms its
// exact permitted bytes using separately enrolled operator mTLS. Prepare opens
// no socket/private credential. Errors emit no partial plan or receipt; missing
// permits and uncertain COMMIT fail closed and never trigger a retry.
func Run(ctx context.Context, action, configPath, candidatesPath string, out io.Writer) error {
	if action != "prepare" && action != "install" && action != "confirm" {
		return recovery.ErrRecovery
	}
	b, err := file(configPath, 2<<20)
	var c Config
	if err != nil || strictjson.Decode(b, &c, 2<<20) != nil {
		return recovery.ErrRecovery
	}
	b, err = file(candidatesPath, 2<<20)
	var retained Retained
	if err != nil || strictjson.Decode(b, &retained, 2<<20) != nil || retained.Version != "aprime-floor-retained/v1" {
		return recovery.ErrRecovery
	}
	candidates := retained.Records
	if len(c.Enrollments) < 1 || len(c.Enrollments) > 16 {
		return recovery.ErrRecovery
	}
	a := recovery.Anchor{ServiceID: c.ServiceID, PreviousIncarnationID: c.PreviousIncarnationID, NextIncarnationID: c.NextIncarnationID}
	for _, e := range c.Enrollments {
		if e.Consumer.CheckpointDirectory != "" {
			return recovery.ErrRecovery
		}
		v, err := validator(e.Consumer)
		if err != nil {
			return recovery.ErrRecovery
		}
		a.Targets = append(a.Targets, recovery.Target{Floor: e.Consumer.Floor, Writer: e.Writer, Recovery: e.Recovery, Verify: v})
	}
	p, err := recovery.Prepare(ctx, a, candidates, codec{})
	if err != nil {
		return recovery.ErrRecovery
	}
	if action == "prepare" {
		b, err := (codec{}).EncodePlan(p)
		if err != nil {
			return recovery.ErrRecovery
		}
		return json.NewEncoder(out).Encode(struct {
			PlanDigest string
			Plan       recovery.Plan
		}{(codec{}).Digest(b), p})
	}
	tls, err := securetls.New(c.Database.TLS)
	if err != nil {
		return recovery.ErrRecovery
	}
	d := c.Database
	operator, err := floorstore.ConnectOperator(ctx, floorstore.Options{Address: d.Address, Port: d.Port, Database: d.Name, User: d.User, TLS: tls})
	if err != nil {
		return recovery.ErrRecovery
	}
	defer func() {
		c, cancel := context.WithTimeout(context.Background(), time.Second)
		defer cancel()
		_ = operator.Close(c)
	}()
	r, err := recovery.Apply(ctx, a, candidates, codec{}, operator, action == "confirm")
	if err != nil {
		return recovery.ErrRecovery
	}
	return json.NewEncoder(out).Encode(r)
}
func file(path string, limit int64) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, recovery.ErrRecovery
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > limit {
		return nil, recovery.ErrRecovery
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || int64(len(b)) > limit {
		return nil, recovery.ErrRecovery
	}
	return b, nil
}
