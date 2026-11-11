package executor

import (
	"context"
	"slices"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/adapters/executorstore"
	"pipeline-tool/internal/aprime/adapters/kubemutate"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/policyheadstore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	app "pipeline-tool/internal/aprime/application/executor"
)

// Connection fixes one management database's independent endpoint/LOGIN/TLS.
// OperationStore and current-head credentials/storage are provisioned separately.
type Connection struct {
	Address    string
	Port       uint16
	Name, User string
	TLS        securetls.Options
}

// ConfigV2 is an explicit new driving profile. Config/Run and their v1 JSON
// remain unchanged; neither entry point probes or falls back to the other mode.
type ConfigV2 struct {
	Version string
	Policy  executorpolicyfile.V2Config
	// PlatformPublicKey is trusted bootstrap separate from capsule bytes. The
	// application's Anchor deliberately excludes public-key bytes from JSON.
	PlatformPublicKey []byte
	Session           app.Session
	Kubernetes        struct {
		Endpoint string
		TLS      securetls.Options
	}
	Database, Authority Connection
}

// RunV2 preflights both roots/current head before optional marker, then uses
// existing locked consume and a separately qualified Create transport. HTTP201
// is receipt metadata only; no terminal outcome, ownership or blind retry follows.
func RunV2(ctx context.Context, configPath, requestPath string) (app.Result, error) {
	var cfg ConfigV2
	var request Request
	if read(configPath, &cfg, 65536) != nil || read(requestPath, &request, 3<<20) != nil {
		return app.Result{}, ErrConfiguration
	}
	return runV2(ctx, cfg, request, nil, nil)
}

func runV2(ctx context.Context, cfg ConfigV2, request Request, fence app.DispatchFence, recovery app.DispatchRecoveryGate) (app.Result, error) {
	if cfg.Version != "aprime-executor/v2" || request.MarkerVersion < 0 || len(cfg.PlatformPublicKey) != 32 {
		return app.Result{}, ErrConfiguration
	}
	cfg.Policy.PlatformAnchor.PublicKey = slices.Clone(cfg.PlatformPublicKey)
	request.Expected.Command.Context.Intent.Template = request.Template
	c := request.Expected.Command
	e := c.Context.Expected
	w := app.Wire{Namespace: e.Namespace, Name: e.DeploymentName, Container: e.Container, ArtifactDigest: e.ArtifactDigest, OwnerRef: c.OwnerRef, OwnerAnnotation: c.OwnerAnnotation, Body: request.Template, Session: c.Session}
	if e.CanonicalizationVersion != app.TemplateBytesV2 || executorcodec.ValidateCreateV2Image(w, cfg.Policy.ExpectedPlatform.Target.Image) != nil {
		return app.Result{}, ErrConfiguration
	}
	captured, err := kubesession.Capture(cfg.Kubernetes.Endpoint, cfg.Kubernetes.TLS, cfg.Session)
	if err != nil {
		return app.Result{}, err
	}
	dbTLS, err := securetls.New(cfg.Database.TLS)
	if err != nil {
		return app.Result{}, err
	}
	authorityTLS, err := securetls.New(cfg.Authority.TLS)
	if err != nil {
		return app.Result{}, err
	}
	ctx, cancel := context.WithTimeout(ctx, 30*time.Second)
	defer cancel()
	store, err := executorstore.Connect(ctx, executorstore.Options{Address: cfg.Database.Address, Port: cfg.Database.Port, Database: cfg.Database.Name, User: cfg.Database.User, TLS: dbTLS})
	if err != nil {
		return app.Result{}, err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = store.Close(cleanup)
	}()
	head, err := policyheadstore.Connect(ctx, policyheadstore.Options{Address: cfg.Authority.Address, Port: cfg.Authority.Port, Database: cfg.Authority.Name, User: cfg.Authority.User, TLS: authorityTLS, Clock: store}, cfg.Policy.Head)
	if err != nil {
		return app.Result{}, err
	}
	defer func() {
		cleanup, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		_ = head.Close(cleanup)
	}()
	source, err := executorpolicyfile.NewV2(cfg.Policy, c, captured, store, head)
	if err != nil {
		return app.Result{}, err
	}
	if _, _, err = source.CurrentQualified(ctx, c); err != nil {
		return app.Result{}, err
	}
	checks, err := executorpolicy.NewQualified(source)
	if err != nil {
		return app.Result{}, err
	}
	transport, err := kubemutate.NewQualifiedCaptured(captured, source)
	if err != nil {
		return app.Result{}, err
	}
	var service *app.Service
	switch {
	case recovery != nil:
		service, err = app.NewRecoverable(store, checks, transport, recovery)
	case fence != nil:
		service, err = app.NewFenced(store, checks, transport, fence)
	default:
		service, err = app.New(store, checks, transport)
	}
	if err != nil {
		return app.Result{}, err
	}
	if request.MarkerVersion > 0 {
		marker, err := store.CommitAdmittedMarker(ctx, request.Expected.Marker.Gate, c.AttemptID, request.MarkerVersion)
		if err != nil {
			return app.Result{}, err
		}
		if request.Expected.Marker.MarkerID != "" && request.Expected.Marker.MarkerID != marker.MarkerID {
			return app.Result{}, app.ErrContext
		}
		request.Expected.Marker = marker
	}
	return service.Execute(ctx, request.Expected)
}
