// Command aprime-secureworkload-retain watches one already admitted CR and
// reports committed admission closures to stdout using a separate SQL identity.
package main

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"net/netip"
	"os"
	"os/signal"
	"syscall"
	"time"

	"pipeline-tool/internal/aprime/adapters/releasestore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/secureworkload"
	"pipeline-tool/internal/aprime/adapters/strictjson"
	"pipeline-tool/internal/aprime/application/workloadretain"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"

	"github.com/go-logr/logr"
	"k8s.io/apimachinery/pkg/api/meta"
	"k8s.io/apimachinery/pkg/fields"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	ctrllog "sigs.k8s.io/controller-runtime/pkg/log"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	metrics "sigs.k8s.io/controller-runtime/pkg/metrics/server"
)

const version = "aprime-secureworkload-retain/v1"
const finalizerVersion = "aprime-secureworkload-retain/v2"

// peer describes one enrolled network endpoint for the Retain controller. Address is a
// numeric host and port. The CA and credential digests bind the TLS files selected for
// that connection. The Kubernetes API and database have separate peer entries.
type peer struct {
	Address, CADigest, CredentialDigest string
	TLS                                 securetls.Options
}

// profile binds a Retain worker to one registration, API endpoint and database login.
// Version selects read-only observation or the lifecycle-finalizer capability. Startup
// checks the two peer credentials are distinct before constructing their clients.
type profile struct {
	Version       string
	Registration  workloadretain.Registration
	API, Database peer
	DatabaseName  string
	DatabaseUser  string
}

// apiReader confines controller-runtime's shared HTTP client to GET on the
// enrolled peer. A redirection is refused before Go can open a second request.
type apiReader struct {
	peer string
	base http.RoundTripper
}

// RoundTrip accepts only HTTPS GET requests for the enrolled API host. A redirect
// response is rejected before another request can be sent. The transport returns an error
// for an out-of-scope request.
func (r apiReader) RoundTrip(req *http.Request) (*http.Response, error) {
	if req.Method != http.MethodGet || req.URL.Scheme != "https" || req.URL.Host != r.peer {
		return nil, errors.New("request outside enrolled Retain API")
	}
	return noRedirect(r.base, req)
}

func noRedirect(base http.RoundTripper, req *http.Request) (*http.Response, error) {
	res, err := base.RoundTrip(req)
	if err == nil && res.StatusCode >= 300 && res.StatusCode < 400 {
		res.Body.Close()
		return nil, errors.New("Retain API redirected the request")
	}
	return res, err
}

// The v2 identity adds only JSON Patch on the exact enrolled resource. The
// server applies its independent RBAC and field-ownership admission policy.
type finalizerTransport struct {
	apiReader
	path string
}

// RoundTrip permits a JSON Patch only at the exact enrolled HTTPS resource path with the
// required patch media type. All other methods use the read transport's checks. The
// underlying API still enforces the caller's actual permissions.
func (t finalizerTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	if req.Method != http.MethodPatch {
		return t.apiReader.RoundTrip(req)
	}
	if req.URL.Scheme != "https" || req.URL.Host != t.peer || req.URL.EscapedPath() != t.path || req.Header.Get("Content-Type") != "application/json-patch+json" {
		return nil, errors.New("patch outside enrolled lifecycle resource")
	}
	return noRedirect(t.base, req)
}

func (p peer) open(at time.Time) (netip.AddrPort, *tls.Config, error) {
	a, err := netip.ParseAddrPort(p.Address)
	if err != nil || a.Port() == 0 || a.Addr().IsUnspecified() || a.Addr().Zone() != "" {
		return netip.AddrPort{}, nil, errors.New("expected a numeric enrolled endpoint")
	}
	identity, err := secureprofile.Client(p.TLS, p.CADigest, p.CredentialDigest, at)
	return a, identity, err
}

func watch(ctx context.Context, path string, out io.Writer) error {
	const limit = 16 << 10
	data, err := secureprofile.Read(path, limit)
	var p profile
	if err != nil || strictjson.Decode(data, &p, limit) != nil || (p.Version != version && p.Version != finalizerVersion) ||
		p.API.CredentialDigest == p.Database.CredentialDigest {
		return errors.New("Retain profile rejected")
	}
	at := time.Now()
	api, identity, err := p.API.open(at)
	if err != nil {
		return err
	}
	db, dbTLS, err := p.Database.open(at)
	if err != nil {
		return err
	}
	store, err := releasestore.NewRetainer(releasestore.Options{Address: db.Addr().String(), Port: db.Port(),
		Database: p.DatabaseName, User: p.DatabaseUser, TLS: dbTLS, Purpose: "retain"})
	if err != nil {
		return err
	}
	tr := &http.Transport{TLSClientConfig: identity, TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 15 * time.Second}
	defer tr.CloseIdleConnections()
	gv := schema.GroupVersion{Group: p.Registration.APIGroup, Version: "v1alpha1"}
	mapper := meta.NewDefaultRESTMapper([]schema.GroupVersion{gv})
	mapper.Add(gv.WithKind("SecureWorkload"), meta.RESTScopeNamespace)
	target := p.Registration.Target
	logger := logr.FromSlogHandler(slog.NewJSONHandler(os.Stderr, nil))
	ctrllog.SetLogger(logger)
	reader := apiReader{api.String(), tr}
	cfg := &rest.Config{Host: "https://" + api.String(), UserAgent: p.Version, Transport: reader}
	if p.Version == finalizerVersion {
		path := "/apis/" + gv.Group + "/" + gv.Version + "/namespaces/" + target.Namespace + "/secureworkloads/" + target.Name
		cfg.Transport = finalizerTransport{reader, path}
	}
	mgr, err := manager.New(cfg, manager.Options{
		Logger:         logger,
		MapperProvider: func(*rest.Config, *http.Client) (meta.RESTMapper, error) { return mapper, nil },
		Cache: cache.Options{DefaultNamespaces: map[string]cache.Config{target.Namespace: {
			FieldSelector: fields.OneTermEqualSelector("metadata.name", target.Name),
		}}},
		Metrics: metrics.Options{BindAddress: "0"}, HealthProbeBindAddress: "0", PprofBindAddress: "0",
	})
	if err != nil {
		return err
	}
	encoder := json.NewEncoder(out)
	if p.Version == finalizerVersion {
		err = secureworkload.RegisterFinalizer(mgr, store, p.Registration, func(d workloadretain.Decision) error { return encoder.Encode(d) })
	} else {
		err = secureworkload.RegisterRetain(mgr, store, p.Registration, func(r workloadretain.Receipt) error { return encoder.Encode(r) })
	}
	if err != nil {
		return err
	}
	return mgr.Start(ctx)
}

func main() {
	if len(os.Args) != 3 || os.Args[1] != "watch" {
		fmt.Fprintln(os.Stderr, "usage: aprime-secureworkload-retain watch PROFILE.json")
		os.Exit(2)
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	if err := watch(ctx, os.Args[2], os.Stdout); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
