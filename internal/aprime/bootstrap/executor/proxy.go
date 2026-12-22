package executor

import (
	"context"
	"encoding/json"
	"io"
	"net"

	"pipeline-tool/internal/aprime/adapters/dispatchfencestore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	app "pipeline-tool/internal/aprime/application/executor"
)

// ProxyConfig is the existing v1 last-hop configuration. Requests cannot
// select its endpoints, capabilities or exact enrolled work.
type ProxyConfig struct {
	Version  string
	Executor ConfigV2
	Fence    Connection
	Work     dispatchfencestore.Pin
}

// ProxyConfigV2 fixes the explicit anchored profile. Its required anchor
// uses an independent PostgreSQL endpoint and an enrolled scope.
type ProxyConfigV2 struct {
	Version  string
	Executor ConfigV2
	Fence    Connection
	Work     dispatchfencestore.Pin
	Anchor   JournalAnchor
}

// JournalAnchor enrolls v2 in an independent PostgreSQL failure domain.
// Its LOGIN can only advance or stop the pinned dispatch scope.
type JournalAnchor struct {
	ID       string
	Database Connection
}

// ProxyConfigV3 fixes the restore-enabled profile. It requires both the
// independently pinned registry and the actual anchor database incarnation.
type ProxyConfigV3 struct {
	Version  string
	Executor ConfigV2
	Fence    Connection
	Work     dispatchfencestore.Pin
	Anchor   RecoverableAnchor
}

// RecoverableAnchor names an exact anchor and an independently controlled
// registry which can freeze its Create capability during an operator restore.
type RecoverableAnchor struct {
	ID, Incarnation, Instance string
	Database, Continuity      Connection
}

// selectedAnchor holds the independent journal enrollment chosen while decoding the
// trusted proxy configuration. Restore-enabled configurations additionally carry the
// registry and anchor incarnation used to qualify a recoverable fence.
type selectedAnchor struct {
	JournalAnchor
	recoverable *RecoverableAnchor
}

// RunProxy performs one qualified Create through a mandatory independent fence.
// A refused or uncertain commit preserves any local consume and emits no POST.
func RunProxy(ctx context.Context, configPath, requestPath string) (app.Result, error) {
	cfg, anchor, err := readProxyConfig(configPath)
	var request Request
	if err != nil || read(requestPath, &request, 3<<20) != nil {
		return app.Result{}, ErrConfiguration
	}
	return runProxy(ctx, cfg, anchor, request)
}

func runProxy(ctx context.Context, cfg ProxyConfig, anchor *selectedAnchor, request Request) (app.Result, error) {
	if cfg.Executor.Version != "aprime-executor/v2" ||
		(requiresRecovery(cfg.Executor.Session.Profile) && (anchor == nil || anchor.recoverable == nil)) {
		return app.Result{}, ErrConfiguration
	}
	for _, primary := range []Connection{cfg.Executor.Database, cfg.Executor.Authority} {
		if !independent(cfg.Fence, primary) {
			return app.Result{}, ErrConfiguration
		}
	}
	connection, err := fenceConnection(cfg.Fence)
	if err != nil {
		return app.Result{}, err
	}
	options := dispatchfencestore.Options{ConnectionOptions: connection, Pin: cfg.Work}
	if anchor != nil {
		for _, primary := range []Connection{cfg.Executor.Database, cfg.Executor.Authority, cfg.Fence} {
			if !independent(anchor.Database, primary) {
				return app.Result{}, ErrConfiguration
			}
		}
		connection, err := fenceConnection(anchor.Database)
		if err != nil {
			return app.Result{}, err
		}
		options.Anchor = &dispatchfencestore.AnchorOptions{ConnectionOptions: connection, ID: anchor.ID}
		if recovery := anchor.recoverable; recovery != nil {
			for _, primary := range []Connection{cfg.Executor.Database, cfg.Executor.Authority, cfg.Fence, anchor.Database} {
				if !independent(recovery.Continuity, primary) {
					return app.Result{}, ErrConfiguration
				}
			}
			connection, err := fenceConnection(recovery.Continuity)
			if err != nil {
				return app.Result{}, err
			}
			options.Anchor.Continuity = &dispatchfencestore.ContinuityOptions{
				ConnectionOptions: connection, Incarnation: recovery.Incarnation, Instance: recovery.Instance,
			}
		}
	}
	fence, err := dispatchfencestore.New(options)
	if err != nil {
		return app.Result{}, err
	}
	if options.Anchor != nil && options.Anchor.Continuity != nil {
		return runV2(ctx, cfg.Executor, request, nil, fence)
	}
	return runV2(ctx, cfg.Executor, request, fence, nil)
}

func readProxyConfig(path string) (ProxyConfig, *selectedAnchor, error) {
	const limit = 65536
	data, err := readInput(path, limit)
	if err != nil {
		return ProxyConfig{}, nil, err
	}
	return decodeProxyConfig(data, limit)
}

func decodeProxyConfig(data []byte, limit int) (ProxyConfig, *selectedAnchor, error) {
	var old ProxyConfig
	if strictjson.Decode(data, &old, limit) == nil && old.Version == "aprime-dispatch-proxy/v1" {
		return old, nil, nil
	}
	var v2 ProxyConfigV2
	if strictjson.Decode(data, &v2, limit) == nil && v2.Version == "aprime-dispatch-proxy/v2" && v2.Anchor.ID != "" {
		cfg := ProxyConfig{Version: v2.Version, Executor: v2.Executor, Fence: v2.Fence, Work: v2.Work}
		return cfg, &selectedAnchor{JournalAnchor: v2.Anchor}, nil
	}
	var v3 ProxyConfigV3
	if strictjson.Decode(data, &v3, limit) != nil || v3.Version != "aprime-dispatch-proxy/v3" ||
		v3.Anchor.ID == "" || v3.Anchor.Incarnation == "" || v3.Anchor.Instance == "" || v3.Anchor.Continuity.Address == "" {
		return ProxyConfig{}, nil, ErrConfiguration
	}
	cfg := ProxyConfig{Version: v3.Version, Executor: v3.Executor, Fence: v3.Fence, Work: v3.Work}
	anchor := JournalAnchor{ID: v3.Anchor.ID, Database: v3.Anchor.Database}
	return cfg, &selectedAnchor{JournalAnchor: anchor, recoverable: &v3.Anchor}, nil
}

func independent(a, b Connection) bool {
	return !(a.Port == b.Port && net.ParseIP(a.Address).Equal(net.ParseIP(b.Address))) &&
		a.TLS.LeafSPKIDigest != b.TLS.LeafSPKIDigest &&
		a.TLS.CertificateFile != b.TLS.CertificateFile && a.TLS.KeyFile != b.TLS.KeyFile
}

func fenceConnection(cfg Connection) (dispatchfencestore.ConnectionOptions, error) {
	tls, err := securetls.New(cfg.TLS)
	return dispatchfencestore.ConnectionOptions{Address: cfg.Address, Port: cfg.Port,
		Database: cfg.Name, User: cfg.User, TLS: tls}, err
}

// DescribeProxyWork emits the data needed for independent enrollment. The
// operator supplies an already authenticated request. Output is unsigned data
// and gives neither registration nor permission to dispatch.
func DescribeProxyWork(requestPath string, out io.Writer) error {
	var request Request
	if out == nil || read(requestPath, &request, 3<<20) != nil {
		return ErrConfiguration
	}
	command := request.Expected.Command
	command.Context.Intent.Template = request.Template
	work, err := dispatchfencestore.Describe(command)
	if err != nil {
		return err
	}
	return json.NewEncoder(out).Encode(work)
}
