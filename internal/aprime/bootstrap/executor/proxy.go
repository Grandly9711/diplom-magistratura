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

// RunProxy performs one qualified Create through a mandatory independent fence.
// A refused or uncertain commit preserves any local consume and emits no POST.
func RunProxy(ctx context.Context, configPath, requestPath string) (app.Result, error) {
	cfg, anchor, err := readProxyConfig(configPath)
	var request Request
	if err != nil || read(requestPath, &request, 3<<20) != nil || cfg.Executor.Version != "aprime-executor/v2" {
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
	}
	fence, err := dispatchfencestore.New(options)
	if err != nil {
		return app.Result{}, err
	}
	return runV2(ctx, cfg.Executor, request, fence)
}

func readProxyConfig(path string) (ProxyConfig, *JournalAnchor, error) {
	const limit = 65536
	data, err := readInput(path, limit)
	if err != nil {
		return ProxyConfig{}, nil, err
	}
	var old ProxyConfig
	if strictjson.Decode(data, &old, limit) == nil && old.Version == "aprime-dispatch-proxy/v1" {
		return old, nil, nil
	}
	var current ProxyConfigV2
	if strictjson.Decode(data, &current, limit) != nil || current.Version != "aprime-dispatch-proxy/v2" || current.Anchor.ID == "" {
		return ProxyConfig{}, nil, ErrConfiguration
	}
	cfg := ProxyConfig{Version: current.Version, Executor: current.Executor, Fence: current.Fence, Work: current.Work}
	return cfg, &current.Anchor, nil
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
