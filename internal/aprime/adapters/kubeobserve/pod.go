package kubeobserve

import (
	"context"
	"crypto/x509"
	"io"
	"mime"
	"net/http"
	"net/url"
	"time"

	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/application/executor"
	obs "pipeline-tool/internal/aprime/application/observation"
	pod "pipeline-tool/internal/aprime/application/podobservation"
)

// PodReader is a distinct explicit Observe capability for eight bounded GETs.
// The old Reader/New remain Deployment-only. Lists are namespace/label scoped;
// no caller/candidate can supply a URL, selector, retry or mutation method.
type PodReader struct {
	base     *Reader
	selector pod.Selector
	clock    executor.Clock
	client   []*x509.Certificate
}

// NewPodReader captures separate mTLS/primary-clock/selection capabilities.
// Missing ports or malformed credentials refuse before any network contact.
func NewPodReader(endpoint string, options securetls.Options, scope obs.Scope, selector pod.Selector, clock executor.Clock) (*PodReader, error) {
	if selector == nil || clock == nil {
		return nil, ErrRead
	}
	base, err := New(endpoint, options, scope)
	if err != nil {
		return nil, ErrRead
	}
	transport, ok := base.client.Transport.(*http.Transport)
	if !ok || len(transport.TLSClientConfig.Certificates) != 1 {
		return nil, ErrRead
	}
	var client []*x509.Certificate
	for _, der := range transport.TLSClientConfig.Certificates[0].Certificate {
		c, err := x509.ParseCertificate(der)
		if err != nil {
			return nil, ErrRead
		}
		client = append(client, c)
	}
	return &PodReader{base, selector, clock, client}, nil
}

// Read requires a confirmed ordinal charge immediately before each actual GET.
// Foreign/ambiguous list membership stops before following its names. Every
// connection is fresh; redirects, pagination, discovery and retries are refused.
func (r *PodReader) Read(ctx context.Context, c pod.Challenge, charge func(context.Context, int64) error) (pod.Bundle, error) {
	if r == nil || charge == nil || c.Identity.Version != pod.Version || c.Identity.Namespace != r.base.scope.Namespace || c.Identity.Name != r.base.scope.Deployment || c.Identity.Container != r.base.scope.Container || c.Identity.EndpointDigest != r.base.scope.EndpointDigest || c.Identity.LeafSPKIDigest != r.base.scope.LeafSPKIDigest {
		return pod.Bundle{}, ErrRead
	}
	ns, name := url.PathEscape(r.base.scope.Namespace), url.PathEscape(r.base.scope.Deployment)
	apps := "/apis/apps/v1/namespaces/" + ns
	core := "/api/v1/namespaces/" + ns
	selector := url.Values{"labelSelector": []string{"app=" + r.base.scope.Deployment}}.Encode()
	var b pod.Bundle
	get := func(ordinal int64, path string, target *[]byte) error {
		if charge(ctx, ordinal) != nil {
			return ErrRead
		}
		data, err := r.get(ctx, path)
		if err != nil {
			return ErrRead
		}
		*target = data
		return nil
	}
	for index, step := range []struct {
		path string
		to   *[]byte
	}{{core, &b.Namespace}, {core + "/serviceaccounts/app-runtime", &b.ServiceAccount}, {apps + "/deployments/" + name, &b.DeploymentBefore}, {apps + "/replicasets?" + selector, &b.ReplicaSets}, {core + "/pods?" + selector, &b.Pods}} {
		if get(int64(index+1), step.path, step.to) != nil {
			return pod.Bundle{}, ErrRead
		}
	}
	names, err := r.selector.Select(c, b)
	if err != nil || !targetName.MatchString(names.ReplicaSet) || len(names.ReplicaSet) > 253 || !targetName.MatchString(names.Pod) || len(names.Pod) > 253 {
		return pod.Bundle{}, ErrRead
	}
	if get(6, apps+"/replicasets/"+url.PathEscape(names.ReplicaSet), &b.ReplicaSet) != nil || get(7, core+"/pods/"+url.PathEscape(names.Pod), &b.Pod) != nil || get(8, apps+"/deployments/"+name, &b.DeploymentAfter) != nil {
		return pod.Bundle{}, ErrRead
	}
	return b, nil
}

func (r *PodReader) get(ctx context.Context, path string) ([]byte, error) {
	now, err := r.clock.Now(ctx)
	if err != nil || !certificatesCurrent(r.client, now) {
		return nil, ErrRead
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, r.base.origin+path, nil)
	if err != nil {
		return nil, ErrRead
	}
	request.Header.Set("Accept", "application/json")
	request.Header.Set("User-Agent", "aprime-pod-observation/v1")
	response, err := r.base.client.Do(request)
	if err != nil {
		return nil, ErrRead
	}
	defer response.Body.Close()
	media, _, err := mime.ParseMediaType(response.Header.Get("Content-Type"))
	if err != nil || response.StatusCode != 200 || media != "application/json" || response.Header.Get("Content-Encoding") != "" || response.TLS == nil {
		return nil, ErrRead
	}
	data, err := io.ReadAll(io.LimitReader(response.Body, pod.MaxResponseBytes+1))
	if err != nil || len(data) == 0 || len(data) > pod.MaxResponseBytes {
		return nil, ErrRead
	}
	now, err = r.clock.Now(ctx)
	if err != nil || !certificatesCurrent(r.client, now) {
		return nil, ErrRead
	}
	for _, chain := range response.TLS.VerifiedChains {
		if certificatesCurrent(chain, now) {
			return data, ctx.Err()
		}
	}
	return nil, ErrRead
}
func certificatesCurrent(chain []*x509.Certificate, at time.Time) bool {
	if at.IsZero() || len(chain) == 0 {
		return false
	}
	for _, c := range chain {
		if c == nil || at.Before(c.NotBefore) || !at.Before(c.NotAfter) {
			return false
		}
	}
	return true
}
