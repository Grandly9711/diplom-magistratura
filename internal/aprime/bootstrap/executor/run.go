// Package executor composes a Linux one-command Create PEP with explicit
// bootstrap credentials, signed local policy leases and an independent rollback
// directory. Request data never supplies keys, endpoints or configuration paths.
package executor

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"os"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/executorpolicy"
	"pipeline-tool/internal/aprime/adapters/executorpolicyfile"
	"pipeline-tool/internal/aprime/adapters/executorstore"
	"pipeline-tool/internal/aprime/adapters/kubemutate"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	app "pipeline-tool/internal/aprime/application/executor"
)

// ErrConfiguration refuses ambiguous/incomplete bootstrap before capabilities.
var ErrConfiguration = errors.New("конфигурация Executor отклонена")

// Config is trusted operator bootstrap, supplied separately from Request.
// Root, checkpoint, credentials, endpoint and captured-session reference are never
// inferred from a DB row, capsule hint or incoming command. Provisioning is explicit.
type Config struct {
	Version                         string
	PolicyFile, CheckpointDirectory string
	Anchor                          executorpolicyfile.Anchor
	Session                         app.Session
	Kubernetes                      struct {
		Endpoint string
		TLS      securetls.Options
	}
	Database struct {
		Address    string
		Port       uint16
		Name, User string
		TLS        securetls.Options
	}
}

// Request is the independently retained command/body from authenticated intake.
// A signed capsule must bind it exactly; accepting JSON is not authorization.
// MarkerVersion=0 uses an already recorded marker, otherwise confirms the joined
// write-ahead marker before fresh consume. No retries or classification occur.
type Request struct {
	Expected      app.Expected
	Template      []byte
	MarkerVersion int64
}

// Run performs one bounded command with strict schema decoding, captured TLS,
// primary clock and signed source preflight before marker. Nil means transport
// metadata was returned (possibly HTTP 403/409), never deployment success.
// Unconfirmed marker/consume COMMIT stops before HTTP and returns no permission.
func Run(ctx context.Context, configPath, requestPath string) (app.Result, error) {
	var cfg Config
	var request Request
	if read(configPath, &cfg, 65536) != nil || read(requestPath, &request, 3<<20) != nil || cfg.Version != "aprime-executor/v1" || cfg.PolicyFile == "" || cfg.CheckpointDirectory == "" || request.MarkerVersion < 0 || len(request.Template) == 0 || len(request.Template) > 1<<20 {
		return app.Result{}, ErrConfiguration
	}
	request.Expected.Command.Context.Intent.Template = request.Template
	// Fail before credential/session/DB composition and before an optional
	// write-ahead marker. The current driving contract enrolls v1 only; parsing
	// a candidate v2 body cannot qualify its platform or select a fallback.
	c := request.Expected.Command
	if c.Context.Expected.CanonicalizationVersion != app.TemplateBytesV1 || executorcodec.ValidateCreateProfile(c.Context.Expected.CanonicalizationVersion,
		app.Wire{Namespace: c.Context.Expected.Namespace, Name: c.Context.Expected.DeploymentName, Container: c.Context.Expected.Container,
			ArtifactDigest: c.Context.Expected.ArtifactDigest, OwnerRef: c.OwnerRef, OwnerAnnotation: c.OwnerAnnotation, Body: request.Template}) != nil {
		return app.Result{}, ErrConfiguration
	}
	captured, err := kubesession.Capture(cfg.Kubernetes.Endpoint, cfg.Kubernetes.TLS, cfg.Session)
	if err != nil {
		return app.Result{}, err
	}
	checkpoint, err := executorpolicyfile.OpenCheckpoint(cfg.CheckpointDirectory)
	if err != nil {
		return app.Result{}, err
	}
	dbTLS, err := securetls.New(cfg.Database.TLS)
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
	source, err := executorpolicyfile.New(cfg.PolicyFile, cfg.Anchor, captured, store, checkpoint)
	if err != nil {
		return app.Result{}, err
	}
	if _, err = source.Current(ctx, request.Expected.Command); err != nil {
		return app.Result{}, err
	}
	checks, err := executorpolicy.New(source)
	if err != nil {
		return app.Result{}, err
	}
	transport, err := kubemutate.NewCaptured(captured)
	if err != nil {
		return app.Result{}, err
	}
	service, err := app.New(store, checks, transport)
	if err != nil {
		return app.Result{}, err
	}
	if request.MarkerVersion > 0 {
		marker, err := store.CommitAdmittedMarker(ctx, request.Expected.Marker.Gate, request.Expected.Command.AttemptID, request.MarkerVersion)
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

func read(path string, value any, limit int) error {
	data, err := readInput(path, limit)
	if err != nil || strictjson.Decode(data, value, limit) != nil {
		return ErrConfiguration
	}
	return nil
}

func readInput(path string, limit int) ([]byte, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, ErrConfiguration
	}
	defer f.Close()
	s, err := f.Stat()
	if err != nil || !s.Mode().IsRegular() || s.Size() > int64(limit) {
		return nil, ErrConfiguration
	}
	data, err := io.ReadAll(io.LimitReader(f, int64(limit)+1))
	if err != nil || len(data) > limit {
		return nil, ErrConfiguration
	}
	return data, nil
}

// WriteResult emits transport/commit metadata even on error. False is an
// unconfirmed consume, not proof of unused state or NO_EFFECT. The caller owns
// display; errors contain no private key material or untrusted document contents.
func WriteResult(w io.Writer, result app.Result) error { return json.NewEncoder(w).Encode(result) }
