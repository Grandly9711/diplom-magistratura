// Package podselection composes metadata-only Pod proof recording/recovery.
// The configured LOGIN must be explicitly enrolled as Controller/selector;
// Kube/signing credentials are refused and no terminal/KMS capability is wired.
package podselection

import (
	"context"
	"encoding/json"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/observationcrypto"
	"pipeline-tool/internal/aprime/adapters/observationstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	pod "pipeline-tool/internal/aprime/application/podobservation"
	selection "pipeline-tool/internal/aprime/application/podselection"
	base "pipeline-tool/internal/aprime/bootstrap/podobservation"
)

// Request supplies a stable command ID and independently retained CAS pins.
// Exact work/head/qualification remain in the separate retained input file.
type Request struct {
	SelectionID string
	Conditions  selection.Conditions
}

func read(path string, dst any, limit int64) error {
	f, err := os.Open(path)
	if err != nil {
		return selection.ErrSelection
	}
	defer f.Close()
	stat, err := f.Stat()
	if err != nil || !stat.Mode().IsRegular() || stat.Size() > limit {
		return selection.ErrSelection
	}
	b, err := io.ReadAll(io.LimitReader(f, limit+1))
	if err != nil || strictjson.Decode(b, dst, int(limit)) != nil {
		return selection.ErrSelection
	}
	return nil
}
func connect(ctx context.Context, c base.Connection, storeID string) (*observationstore.PodSelectionStore, error) {
	tls, err := securetls.New(c.TLS)
	if err != nil {
		return nil, selection.ErrSelection
	}
	return observationstore.ConnectPodSelection(ctx, observationstore.Options{Address: c.Address, Port: c.Port, Database: c.Name, User: c.User, TLS: tls}, storeID)
}
func closeStore(store *observationstore.PodSelectionStore) {
	ctx, cancel := context.WithTimeout(context.Background(), time.Second)
	defer cancel()
	_ = store.Close(ctx)
}

// RunRecord verifies the retained frame/authority, prepares, then re-verifies
// inside a separate recording transaction. Only a confirmed receipt is printed.
func RunRecord(ctx context.Context, configPath, retainedPath, requestPath string, out io.Writer) error {
	if out == nil {
		return selection.ErrSelection
	}
	var request Request
	if read(requestPath, &request, 65536) != nil {
		return selection.ErrSelection
	}
	return base.WithInspector(ctx, configPath, retainedPath, func(inspector *pod.Service, expected pod.Expected, database base.Connection) error {
		store, err := connect(ctx, database, expected.Work.StoreID)
		if err != nil {
			return selection.ErrSelection
		}
		defer closeStore(store)
		service, err := selection.New(store, inspector, observationcrypto.PodVerifier{})
		if err != nil {
			return err
		}
		proposal, err := service.Prepare(ctx, selection.Expected{SelectionID: request.SelectionID, Pod: expected, Conditions: request.Conditions})
		if err != nil {
			return err
		}
		receipt, err := service.Record(ctx, proposal)
		if err != nil {
			return err
		}
		return json.NewEncoder(out).Encode(receipt)
	})
}

// RunRead exposes explicitly historical stable-ID metadata even when proof or
// external authority has since expired/revoked. No head/key/crypto approval is
// inferred; primary LOGIN/OID/scope, store and actual TLS validity remain checked.
func RunRead(ctx context.Context, configPath, id string, out io.Writer) error {
	var c base.Config
	if out == nil || read(configPath, &c, 1<<20) != nil || c.Version != "aprime-pod-process/v1" || c.Purpose != "controller" || c.WitnessPrivateKey != "" || c.Kubernetes.Endpoint != "" || c.Kubernetes.TLS != (securetls.Options{}) {
		return selection.ErrSelection
	}
	store, err := connect(ctx, c.Database, c.Scope.StoreID)
	if err != nil {
		return selection.ErrSelection
	}
	defer closeStore(store)
	record, err := store.ReadPodSelection(ctx, id)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(struct {
		Historical bool
		Record     selection.Recorded
	}{true, record})
}
