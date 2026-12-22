// Package deliverydispatch composes the two scoped relay connections for a
// bounded invocation. It opens no publication, feed or consumer capability.
package deliverydispatch

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/floorstore"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	dispatch "pipeline-tool/internal/aprime/application/deliverydispatch"
	"pipeline-tool/internal/aprime/application/deliveryjob"
	"pipeline-tool/internal/aprime/application/truststatecycle"
	"pipeline-tool/internal/aprime/bootstrap/podoutcomecurrent"
	cycle "pipeline-tool/internal/aprime/bootstrap/truststatecycle"
)

// config binds a relay invocation to one publication scope and bounded waiting policy.
// Source and Floor describe separately provisioned database connections for reading a
// confirmed publication and enqueuing it at the recipient.
type config struct {
	Version       string
	Policy        truststatecycle.Policy
	Scope         deliveryjob.Scope
	Source, Floor podoutcomecurrent.Connection
}

func readConfig(path string) (config, error) {
	const limit = 32768
	f, err := os.Open(path)
	if err != nil {
		return config{}, dispatch.ErrDispatch
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || !info.Mode().IsRegular() || info.Size() > limit {
		return config{}, dispatch.ErrDispatch
	}
	raw, err := io.ReadAll(io.LimitReader(f, limit+1))
	var c config
	if err != nil || strictjson.Decode(raw, &c, limit) != nil || c.Version != "aprime-pod-trust-state-delivery-relay/v2" ||
		!c.Policy.Valid() || !c.Scope.Valid() {
		return config{}, dispatch.ErrDispatch
	}
	return c, nil
}

// Run loads one relay enrollment, waits for a confirmed publication and
// outputs its immutable queue row only after confirmed enqueue COMMIT.
func Run(ctx context.Context, path string, out, diagnostics io.Writer) error {
	if out == nil || diagnostics == nil || ctx.Err() != nil {
		return dispatch.ErrDispatch
	}
	c, err := readConfig(path)
	if err != nil {
		return err
	}
	sourceTLS, err := securetls.New(c.Source.TLS)
	if err != nil {
		return dispatch.ErrDispatch
	}
	floorTLS, err := securetls.New(c.Floor.TLS)
	if err != nil {
		return dispatch.ErrDispatch
	}
	source, err := observationstore.Connect(ctx, observationstore.Options{
		Address: c.Source.Address, Port: c.Source.Port, Database: c.Source.Name, User: c.Source.User, TLS: sourceTLS,
	})
	if err != nil {
		return dispatch.ErrDispatch
	}
	defer closeDB(source.Close)
	queue, err := floorstore.ConnectDeliveryQueue(ctx, floorstore.Options{
		Address: c.Floor.Address, Port: c.Floor.Port, Database: c.Floor.Name, User: c.Floor.User, TLS: floorTLS,
	}, c.Scope)
	if err != nil {
		return dispatch.ErrDispatch
	}
	defer closeDB(queue.Close)
	result, err := dispatch.Relay(ctx, cycle.Environment(diagnostics), c.Policy, c.Scope,
		observationstore.PodPublicationDispatch{Store: source, SnapshotID: c.Scope.SnapshotID, Purpose: c.Scope.Purpose}, queue)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(result)
}

func closeDB(close func(context.Context) error) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	_ = close(ctx)
}
