//go:build envtest

package secureworkload

import (
	"encoding/pem"
	"errors"
	"maps"
	"net/http"
	"net/http/httptest"
	"net/http/httputil"
	"net/url"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync/atomic"
	"testing"

	"k8s.io/client-go/rest"
	"pipeline-tool/conformance/truststatefixture"
	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
	"pipeline-tool/internal/aprime/adapters/securetls"
)

// testLostCommandReply closes the downstream loopback connection only after
// the real API has accepted the registered status PUT. Both CLI processes use
// the same enrolled relay, signing receipt, target and certificate.
func (api *localAPI) testLostCommandReply(t *testing.T, binary, input string, original map[string]any, writer *rest.Config, name, digest string) {
	t.Helper()
	obj := readCR(t, api.admin, name)
	if obj.Object["status"] != nil {
		t.Fatal("lost-reply control needs an unpublished CR")
	}
	target := targetOf(obj)
	target.ClusterIdentity = original["ClusterIdentity"].(string)
	profile := maps.Clone(original)
	profile["RegistrationDigest"] = enrollCommand(t, input, target, digest)
	pki := truststatefixture.NewPKI(t, "status-relay.fixture.test")
	profile["TLS"] = pki.Client
	ca, err := os.ReadFile(pki.Client.CAFile)
	must(t, err)
	cert, err := os.ReadFile(pki.Client.CertificateFile)
	must(t, err)
	block, _ := pem.Decode(cert)
	if block == nil {
		t.Fatal("missing fixture writer")
	}
	profile["CADigest"], profile["CredentialDigest"] = outcomecrypto.Digest(ca), outcomecrypto.Digest(block.Bytes)
	upstream, err := url.Parse(writer.Host)
	must(t, err)
	rt, err := rest.TransportFor(writer)
	must(t, err)
	var dropped atomic.Bool
	drop := errors.New("fixture lost committed response")
	proxy := &httputil.ReverseProxy{
		Rewrite: func(r *httputil.ProxyRequest) { r.SetURL(upstream) }, Transport: rt,
		ModifyResponse: func(r *http.Response) error {
			if r.Request.Method == http.MethodPut && r.StatusCode == http.StatusOK && dropped.CompareAndSwap(false, true) {
				return drop
			}
			return nil
		},
		ErrorHandler: func(w http.ResponseWriter, _ *http.Request, err error) {
			if errors.Is(err, drop) {
				conn, _, err := http.NewResponseController(w).Hijack()
				if err == nil {
					_ = conn.Close()
					return
				}
			}
			http.Error(w, "relay failure", http.StatusBadGateway)
		},
	}
	path := "/apis/" + fixtureGroup + "/v1alpha1/namespaces/" + target.Namespace + "/secureworkloads/" + name
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if (r.Method == http.MethodGet && r.URL.Path == path) || (r.Method == http.MethodPut && r.URL.Path == path+"/status") {
			proxy.ServeHTTP(w, r)
			return
		}
		http.NotFound(w, r)
	}))
	server.TLS, err = securetls.Server(pki.Server)
	must(t, err)
	server.StartTLS()
	t.Cleanup(server.Close)
	profile["APIAddress"] = server.Listener.Addr().String()
	profilePath := writeFixtureJSON(t, filepath.Join(t.TempDir(), "relay.json"), profile)
	offset := len(api.commandAudit(t, name))
	_, diag := startStatusCommand(t, binary, profilePath, input).finish(t)
	saved := readCR(t, api.admin, name)
	if !dropped.Load() || !strings.Contains(diag, "EOF") || saved.Object["status"] == nil || saved.GetResourceVersion() == obj.GetResourceVersion() {
		t.Fatalf("lost reply: dropped=%v error=%q saved_rv=%s", dropped.Load(), diag, saved.GetResourceVersion())
	}
	retry, diag := startStatusCommand(t, binary, profilePath, input).finish(t)
	if diag != "" || retry.Action != "unchanged" || retry.Target != target || retry.AttestationDigest != digest ||
		retry.ResourceVersion != saved.GetResourceVersion() {
		t.Fatalf("after lost reply: receipt=%+v error=%q", retry, diag)
	}
	want := []string{"aprime-publish-one get 200", "aprime-publish-one update 200", "aprime-publish-one get 200"}
	eventually(t, func() bool { return len(api.commandAudit(t, name)) >= offset+len(want) })
	got := api.commandAudit(t, name)[offset:]
	if !slices.Equal(got, want) {
		t.Fatalf("lost-reply API audit=%v", got)
	}
	t.Logf("first_exit=1 first_stdout_bytes=0 relay_dropped_after=200 retry_exit=0 action=%s saved_rv=%s audit=%v",
		retry.Action, saved.GetResourceVersion(), got)
}
