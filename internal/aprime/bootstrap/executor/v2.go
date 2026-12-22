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
	"pipeline-tool/internal/aprime/adapters/strictjson"
	app "pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

// Connection identifies a single enrolled PostgreSQL address, port, database name, login
// and TLS profile for executor bootstrap. Each participating authority receives its own
// connection configuration and credential material.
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
		Endpoint     string
		SOCKSAddress string `json:",omitempty"`
		SAMAddress   string `json:",omitempty"`
		Destination  string `json:",omitempty"`
		TLS          securetls.Options
	}
	Database, Authority Connection
}

// RunV2 selects standalone direct mTLS or a pinned Tor/I2P route with the proxy v3
// bootstrap and its independent continuity gate. Both paths verify current
// policy before the optional marker. HTTP 201 is transport receipt metadata.
func RunV2(ctx context.Context, configPath, requestPath string) (app.Result, error) {
	const configLimit = 65536
	data, err := readInput(configPath, configLimit)
	var request Request
	if err != nil || read(requestPath, &request, 3<<20) != nil {
		return app.Result{}, ErrConfiguration
	}
	var cfg ConfigV2
	if strictjson.Decode(data, &cfg, configLimit) == nil && cfg.Version == "aprime-executor/v2" {
		return runV2(ctx, cfg, request, nil, nil)
	}
	proxy, anchor, err := decodeProxyConfig(data, configLimit)
	if err != nil || anchor == nil || anchor.recoverable == nil || !requiresRecovery(proxy.Executor.Session.Profile) {
		return app.Result{}, ErrConfiguration
	}
	return runProxy(ctx, proxy, anchor, request)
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
	profile := plan.TransportProfile(cfg.Session.Profile)
	if requiresRecovery(cfg.Session.Profile) && recovery == nil {
		return app.Result{}, ErrConfiguration
	}
	captured, err := captureV2Session(cfg, c)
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
	var transport app.Transport
	switch profile {
	case plan.TorExitTLS:
		transport, err = kubemutate.NewTorExitTLS(captured, source)
	case plan.I2PDestinationTLS:
		transport, err = kubemutate.NewI2PDestinationTLS(captured, source)
	default:
		transport, err = kubemutate.NewQualifiedCaptured(captured, source)
	}
	if err != nil {
		return app.Result{}, err
	}
	var service *app.Service
	switch {
	case profile == plan.TorExitTLS:
		service, err = app.NewTorExitTLS(store, checks, transport, recovery)
	case profile == plan.I2PDestinationTLS:
		service, err = app.NewI2PDestinationTLS(store, checks, transport, recovery)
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

func captureV2Session(cfg ConfigV2, command app.Command) (*kubesession.Captured, error) {
	profile := cfg.Session.Profile
	if cfg.Session != command.Session || profile != command.Context.Expected.TransportProfile || profile != command.Context.Intent.Transport {
		return nil, ErrConfiguration
	}
	kube := cfg.Kubernetes
	hasSAM := kube.SAMAddress != "" || kube.Destination != ""
	switch plan.TransportProfile(profile) {
	case plan.DirectMTLS:
		if kube.SOCKSAddress == "" && !hasSAM {
			return kubesession.Capture(kube.Endpoint, kube.TLS, cfg.Session)
		}
	case plan.TorExitTLS:
		if !hasSAM {
			return kubesession.CaptureTorExit(kube.Endpoint, kube.SOCKSAddress, kube.TLS, cfg.Session)
		}
	case plan.I2PDestinationTLS:
		target := cfg.Policy.ExpectedPlatform.Target
		if kube.SOCKSAddress == "" && target.EndpointDigest == cfg.Session.EndpointDigest && target.LeafSPKIDigest == cfg.Session.LeafSPKIDigest {
			return kubesession.CaptureI2PDestination(kube.Endpoint, kube.SAMAddress, kube.Destination, kube.TLS, target.CADigest, cfg.Session)
		}
	}
	return nil, ErrConfiguration
}

func requiresRecovery(profile string) bool {
	return profile == string(plan.TorExitTLS) || profile == string(plan.I2PDestinationTLS)
}
