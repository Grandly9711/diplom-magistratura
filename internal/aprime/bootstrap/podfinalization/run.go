// Package podfinalization composes qualified Pod terminal writes and historical
// recovery. Only the separate enrolled finalizer LOGIN is accepted by SQL. No
// Kubernetes, active-binding, signer, KMS or publication capability is wired.
package podfinalization

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	final "pipeline-tool/internal/aprime/application/podfinalization"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	intake "pipeline-tool/internal/aprime/application/releaseadmission"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
)

// Request supplies independently retained CI/plan/current-version pins and stable
// command/selection IDs. Exact Pod work/head/qualification comes from retained.
type Request struct {
	CommandID, SelectionID, PlanID, PlanDigest string
	Context                                    intake.Context
	Conditions                                 selection.Conditions
}

func read(path string, dst any, limit int64) error {
	f, err := os.Open(path)
	if err != nil {
		return final.ErrFinalization
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > limit {
		return final.ErrFinalization
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || strictjson.Decode(b, dst, int(limit)) != nil {
		return final.ErrFinalization
	}
	return nil
}
func connect(ctx context.Context, c base.Connection, storeID string) (*observationstore.PodFinalizationStore, error) {
	tls, err := securetls.New(c.TLS)
	if err != nil {
		return nil, final.ErrFinalization
	}
	return observationstore.ConnectPodFinalization(ctx, observationstore.Options{Address: c.Address, Port: c.Port, Database: c.Name, User: c.User, TLS: tls}, storeID)
}
func closeStore(store *observationstore.PodFinalizationStore) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	_ = store.Close(ctx)
}

// RunFinalize verifies exact selected bytes/CI/plan, then re-verifies inside a
// separate primary transaction and prints only a confirmed historical receipt.
func RunFinalize(ctx context.Context, configPath, retainedPath, requestPath string, out io.Writer) error {
	var request Request
	if out == nil || read(requestPath, &request, 65536) != nil {
		return final.ErrFinalization
	}
	return base.WithInspector(ctx, configPath, retainedPath, func(inspector *pod.Service, expected pod.Expected, database base.Connection) error {
		store, err := connect(ctx, database, expected.Work.StoreID)
		if err != nil {
			return final.ErrFinalization
		}
		defer closeStore(store)
		service, err := final.New(store, inspector, observationcrypto.PodVerifier{})
		if err != nil {
			return err
		}
		request.Context.Intent.Template = slices.Clone(expected.Work.Template)
		authorization, err := service.Authorize(ctx, final.Expected{CommandID: request.CommandID, SelectionID: request.SelectionID, PlanID: request.PlanID, PlanDigest: request.PlanDigest, Pod: expected, Context: request.Context, Conditions: request.Conditions})
		if err != nil {
			return err
		}
		receipt, err := service.Finalize(ctx, authorization)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(receipt)
	})
}

// RunRead emits explicitly historical metadata even after evidence/head/key
// revocation. It checks scoped LOGIN/OID, primary/store and TLS, not current
// proof trust; DB succeeded alone never becomes a CI acceptance result.
func RunRead(ctx context.Context, configPath, id string, out io.Writer) error {
	var c base.Config
	if out == nil || read(configPath, &c, 1<<20) != nil || c.Version != "aprime-pod-process/v1" || c.Purpose != "controller" || c.WitnessPrivateKey != "" || c.Kubernetes.Endpoint != "" || c.Kubernetes.TLS != (securetls.Options{}) {
		return final.ErrFinalization
	}
	store, err := connect(ctx, c.Database, c.Scope.StoreID)
	if err != nil {
		return err
	}
	defer closeStore(store)
	completion, err := store.ReadPodFinalization(ctx, id)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(struct {
		Historical bool
		Completion final.Completion
	}{true, completion})
}
