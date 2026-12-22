package main

import (
	"context"
	"crypto/tls"
	"io"
	"log/slog"
	"net/http"
	"net/netip"
	"time"

	"github.com/go-logr/logr"
	"k8s.io/apimachinery/pkg/api/meta"
	"k8s.io/apimachinery/pkg/fields"
	"k8s.io/apimachinery/pkg/runtime/schema"
	"k8s.io/client-go/rest"
	"sigs.k8s.io/controller-runtime/pkg/cache"
	ctrllog "sigs.k8s.io/controller-runtime/pkg/log"
	"sigs.k8s.io/controller-runtime/pkg/manager"
	"sigs.k8s.io/controller-runtime/pkg/metrics/server"

	"pipeline-tool/internal/aprime/adapters/releasestore"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/secureworkload"
	"pipeline-tool/internal/aprime/bootstrap/secureprofile"
)

// profile binds one independently registered cluster to an API reader and
// a different PostgreSQL intake LOGIN. No file paths are taken from Git.
type profile struct {
	Version, ClusterIdentity, ScopeID, PolicyFile string
	API, Database                                 peer
	DatabaseName, DatabaseUser                    string
}

type peer struct {
	Address, CADigest, CredentialDigest string
	TLS                                 securetls.Options
}

func (p peer) open(at time.Time) (netip.AddrPort, *tls.Config, error) {
	addr, err := netip.ParseAddrPort(p.Address)
	if err != nil || addr.Port() == 0 || addr.Addr().IsUnspecified() || addr.Addr().Zone() != "" {
		return netip.AddrPort{}, nil, errProfile
	}
	cfg, err := secureprofile.Client(p.TLS, p.CADigest, p.CredentialDigest, at)
	return addr, cfg, err
}

// apiReader confines list/watch and fresh GETs to the enrolled API paths.
// The server independently restricts list/watch by resource name via RBAC.
type apiReader struct {
	host, collection, name string
	transport              http.RoundTripper
}

func (a apiReader) RoundTrip(req *http.Request) (*http.Response, error) {
	path := req.URL.EscapedPath()
	if req.Method != http.MethodGet || req.URL.Scheme != "https" || req.URL.Host != a.host ||
		(path != a.collection && path != a.collection+"/"+a.name) {
		return nil, errProfile
	}
	if path == a.collection && req.URL.Query().Get("fieldSelector") != fields.OneTermEqualSelector("metadata.name", a.name).String() {
		return nil, errProfile
	}
	res, err := a.transport.RoundTrip(req)
	if err == nil && res.StatusCode >= 300 && res.StatusCode < 400 {
		res.Body.Close()
		return nil, errProfile
	}
	return res, err
}

func watch(ctx context.Context, path string, r release, out, diagnostic io.Writer) error {
	var p profile
	e := r.Context.Expected
	if read(path, 32<<10, &p) != nil || p.Version != version || p.ClusterIdentity != e.ClusterIdentity ||
		p.ScopeID == "" || p.DatabaseName == "" || p.DatabaseUser == "" || p.API.CredentialDigest == p.Database.CredentialDigest {
		return errProfile
	}
	if _, err := policyFile(p.PolicyFile).Current(ctx, p.ScopeID); err != nil {
		return err
	}
	now := time.Now()
	api, identity, err := p.API.open(now)
	if err != nil {
		return err
	}
	db, dbTLS, err := p.Database.open(now)
	if err != nil {
		return err
	}
	store := admissionStore{releasestore.Options{Address: db.Addr().String(), Port: db.Port(), Database: p.DatabaseName,
		User: p.DatabaseUser, TLS: dbTLS, Purpose: "intake"}}
	submit, err := submitter(store, p, r, out)
	if err != nil {
		return err
	}
	tr := &http.Transport{TLSClientConfig: identity, TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 15 * time.Second}
	defer tr.CloseIdleConnections()
	return runController(ctx, api.String(), tr, r, submit, diagnostic)
}

func runController(ctx context.Context, host string, tr http.RoundTripper, r release, submit secureworkload.SubmitWorkload, diagnostic io.Writer) error {
	e := r.Context.Expected
	gvk := secureworkload.IntakeKind()
	collection := "/apis/" + gvk.GroupVersion().String() + "/namespaces/" + e.Namespace + "/secureworkloads"
	reader := apiReader{host, collection, e.ResourceName, tr}
	cfg := &rest.Config{Host: "https://" + host, UserAgent: version, Transport: reader}
	logger := logr.FromSlogHandler(slog.NewJSONHandler(diagnostic, nil))
	ctrllog.SetLogger(logger)
	mapper := meta.NewDefaultRESTMapper([]schema.GroupVersion{gvk.GroupVersion()})
	mapper.Add(gvk, meta.RESTScopeNamespace)
	mgr, err := manager.New(cfg, manager.Options{
		Logger: logger, MapperProvider: func(*rest.Config, *http.Client) (meta.RESTMapper, error) { return mapper, nil },
		Cache: cache.Options{DefaultNamespaces: map[string]cache.Config{e.Namespace: {
			FieldSelector: fields.OneTermEqualSelector("metadata.name", e.ResourceName),
		}}},
		Metrics: server.Options{BindAddress: "0"}, HealthProbeBindAddress: "0", PprofBindAddress: "0",
	})
	if err != nil {
		return err
	}
	if err := secureworkload.RegisterIntake(mgr, r.Context, submit); err != nil {
		return err
	}
	return mgr.Start(ctx)
}
