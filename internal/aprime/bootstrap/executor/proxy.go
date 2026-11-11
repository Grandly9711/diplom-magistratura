package executor

import (
	"context"
	"encoding/json"
	"io"

	"pipeline-tool/internal/aprime/adapters/dispatchfencestore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	app "pipeline-tool/internal/aprime/application/executor"
)

// ProxyConfig is the explicit restore-enabled last-hop profile. Only this
// process receives the scope's MutateOwned identity and external burn LOGIN.
// The input request cannot select an alternate profile, endpoint or work pin.
type ProxyConfig struct {
	Version  string
	Executor ConfigV2
	Fence    Connection
	Work     dispatchfencestore.Pin
}

// RunProxy performs one qualified Create through a mandatory independent fence.
// A denied or uncertain burn leaves the local marker consumed and emits no POST.
func RunProxy(ctx context.Context, configPath, requestPath string) (app.Result, error) {
	var cfg ProxyConfig
	var request Request
	if read(configPath, &cfg, 65536) != nil || read(requestPath, &request, 3<<20) != nil ||
		cfg.Version != "aprime-dispatch-proxy/v1" || cfg.Executor.Version != "aprime-executor/v2" {
		return app.Result{}, ErrConfiguration
	}
	for _, primary := range []Connection{cfg.Executor.Database, cfg.Executor.Authority} {
		if cfg.Fence.Address == primary.Address && cfg.Fence.Port == primary.Port ||
			cfg.Fence.TLS.LeafSPKIDigest == primary.TLS.LeafSPKIDigest ||
			cfg.Fence.TLS.CertificateFile == primary.TLS.CertificateFile ||
			cfg.Fence.TLS.KeyFile == primary.TLS.KeyFile {
			return app.Result{}, ErrConfiguration
		}
	}
	tls, err := securetls.New(cfg.Fence.TLS)
	if err != nil {
		return app.Result{}, err
	}
	fence, err := dispatchfencestore.New(dispatchfencestore.Options{
		Address: cfg.Fence.Address, Port: cfg.Fence.Port, Database: cfg.Fence.Name,
		User: cfg.Fence.User, TLS: tls, Pin: cfg.Work,
	})
	if err != nil {
		return app.Result{}, err
	}
	return runV2(ctx, cfg.Executor, request, fence)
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
