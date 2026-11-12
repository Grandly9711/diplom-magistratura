// Package kubemutate performs one exact Deployment POST with dedicated
// MutateOwned credentials and an opaque PEP command. No retry/redirect/fallback.
package kubemutate

import (
	"bytes"
	"context"
	"crypto/sha256"
	"crypto/tls"
	"encoding/hex"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/executorcodec"
	"pipeline-tool/internal/aprime/adapters/kubesession"
	"pipeline-tool/internal/aprime/adapters/securetls"
	"pipeline-tool/internal/aprime/adapters/torroute"
	"pipeline-tool/internal/aprime/application/executor"
	"pipeline-tool/internal/aprime/plan"
)

// ErrSend denotes an unavailable/refused call, not NO_EFFECT. The consumed
// marker must remain even when TLS or reading a response failed.
var ErrSend = errors.New("executor: exact Kubernetes call refused or unavailable")

// Creator owns one explicit route and cloned mTLS identity. Each Send checks
// the frozen command and rechecks current authority before writing HTTP.
type Creator struct {
	origin    string
	identity  *tls.Config
	session   executor.Session
	profile   string
	authority CreateAuthority
	route     torroute.Route
	dialProxy func(context.Context, string, string) (net.Conn, error)
	dialI2P   func(context.Context, string, string) (net.Conn, error)
}

// CreateAuthority authenticates current dual-root authority for one exact wire.
// The qualified constructor requires it; a profile string/DB label is insufficient.
type CreateAuthority interface {
	CheckCreate(context.Context, executor.Wire) error
}

var _ executor.Transport = (*Creator)(nil)

// New checks captured-session correspondence before I/O. The DER digest binds
// the actual client certificate, not an unverified credential-ref label.
func New(endpoint string, o securetls.Options, s executor.Session) (*Creator, error) {
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "https" || net.ParseIP(u.Hostname()) == nil || u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.Fragment != "" || u.Opaque != "" || s.Profile != "direct_mtls" || s.Capability != "mutate_owned" || s.LeafSPKIDigest != o.LeafSPKIDigest {
		return nil, ErrSend
	}
	u.Path = ""
	u.RawPath = ""
	u.Host = strings.ToLower(u.Host)
	if digest([]byte(u.String())) != s.EndpointDigest {
		return nil, ErrSend
	}
	identity, err := securetls.New(o)
	if err != nil || len(identity.Certificates) != 1 || len(identity.Certificates[0].Certificate) == 0 || digest(identity.Certificates[0].Certificate[0]) != s.CredentialDigest {
		return nil, ErrSend
	}
	identity.NextProtos = []string{"http/1.1"}
	return &Creator{origin: u.String(), identity: identity, session: s, profile: executor.TemplateBytesV1}, nil
}

// NewCaptured binds the same sealed client whose metadata the policy source
// checks. It performs no file reopen or I/O and accepts no replacement endpoint,
// credentials or session. A zero handle refuses before any command can send.
func NewCaptured(captured *kubesession.Captured) (*Creator, error) {
	s := captured.Describe().Session
	endpoint, identity, err := captured.Client(s)
	if err != nil {
		return nil, ErrSend
	}
	identity.NextProtos = []string{"http/1.1"}
	return &Creator{origin: endpoint, identity: identity, session: s, profile: executor.TemplateBytesV1}, nil
}

// NewQualifiedCaptured is a separate v2-only mode with mandatory current source.
// Existing constructors remain v1-only. No version probing/fallback occurs.
func NewQualifiedCaptured(captured *kubesession.Captured, authority CreateAuthority) (*Creator, error) {
	if authority == nil {
		return nil, ErrSend
	}
	c, err := NewCaptured(captured)
	if err != nil {
		return nil, err
	}
	c.profile, c.authority = executor.TemplateBytesV2, authority
	return c, nil
}

// Send claims once and returns metadata only. Lost replies, HTTP errors and
// AlreadyExists never trigger retry, SSA fallback or an outcome transition.
func (c *Creator) Send(ctx context.Context, command executor.AuthorizedCommand) (executor.Response, error) {
	if c == nil || (c.identity == nil && c.dialI2P == nil) {
		return executor.Response{}, ErrSend
	}
	w, recheck, err := command.Claim()
	if err != nil {
		return executor.Response{}, err
	}
	// Existing constructors keep their exact v1 guard. The separate v2 mode
	// additionally requires current dual-root authority; body shape never selects it.
	if c.profile == executor.TemplateBytesV1 {
		if w.Session != c.session || w.TemplateProfile != executor.TemplateBytesV1 || executorcodec.ValidateCreateProfile(w.TemplateProfile, w) != nil {
			return executor.Response{}, ErrSend
		}
	} else if c.profile == executor.TemplateBytesV2 {
		if w.Session != c.session || w.TemplateProfile != executor.TemplateBytesV2 || executorcodec.ValidateCreateProfile(w.TemplateProfile, w) != nil || c.authority == nil || c.authority.CheckCreate(ctx, w) != nil {
			return executor.Response{}, ErrSend
		}
	} else {
		return executor.Response{}, ErrSend
	}
	if err = ctx.Err(); err != nil {
		return executor.Response{}, err
	}
	u, _ := url.Parse(c.origin)
	port := u.Port()
	if port == "" {
		port = "443"
	}
	addressExpected := net.JoinHostPort(u.Hostname(), port)
	endpoint := c.origin + "/apis/apps/v1/namespaces/" + url.PathEscape(w.Namespace) + "/deployments?fieldManager=a-prime-executor"
	budget := 10 * time.Second
	if c.session.Profile == string(plan.I2PDestinationTLS) {
		budget = 30 * time.Second
	}
	dispatch, cancel := context.WithTimeout(ctx, budget)
	defer cancel()
	request, err := http.NewRequestWithContext(dispatch, http.MethodPost, endpoint, bytes.NewReader(w.Body))
	if err != nil {
		return executor.Response{}, ErrSend
	}
	request.GetBody = nil
	request.Header.Set("Content-Type", "application/json")
	request.Header.Set("Accept", "application/json")
	userAgent := "aprime-executor/v1"
	if c.profile == executor.TemplateBytesV2 {
		userAgent = "aprime-executor/v2"
	}
	request.Header.Set("User-Agent", userAgent)
	dialOnce := make(chan struct{}, 1)
	dialOnce <- struct{}{}
	transport := &http.Transport{Proxy: nil, DisableKeepAlives: true, DisableCompression: true, MaxConnsPerHost: 1, ForceAttemptHTTP2: false, TLSNextProto: map[string]func(string, *tls.Conn) http.RoundTripper{}, ResponseHeaderTimeout: 5 * time.Second}
	if c.session.Profile != string(plan.DirectMTLS) {
		transport.DialContext = func(context.Context, string, string) (net.Conn, error) { return nil, ErrSend }
	}
	transport.DialTLSContext = func(call context.Context, network, address string) (net.Conn, error) {
		select {
		case <-dialOnce:
		default:
			return nil, ErrSend
		}
		if address != addressExpected {
			return nil, ErrSend
		}
		conn, err := c.openTLS(call, dispatch, network, address)
		if err != nil {
			return nil, ErrSend
		}
		// http.Transport can detach its dial context from request cancellation.
		// Run the pre-write checks under the bounded request context itself.
		if err = recheck(dispatch); err != nil {
			_ = conn.Close()
			return nil, err
		}
		if c.profile == executor.TemplateBytesV2 && (c.authority == nil || c.authority.CheckCreate(dispatch, w) != nil) {
			_ = conn.Close()
			return nil, ErrSend
		}
		if dispatch.Err() != nil {
			_ = conn.Close()
			return nil, ErrSend
		}
		return conn, nil
	}
	defer transport.CloseIdleConnections()
	client := &http.Client{Transport: transport, Timeout: budget, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	response, err := client.Do(request)
	if err != nil {
		switch {
		case errors.Is(err, executor.ErrDispatchRecovery):
			return executor.Response{}, executor.ErrDispatchRecovery
		case errors.Is(err, executor.ErrDispatchRollback):
			return executor.Response{}, executor.ErrDispatchRollback
		case errors.Is(err, executor.ErrDispatchJournal):
			return executor.Response{}, executor.ErrDispatchJournal
		case errors.Is(err, executor.ErrDispatchFence):
			return executor.Response{}, executor.ErrDispatchFence
		}
		return executor.Response{}, ErrSend
	}
	defer response.Body.Close()
	body, err := io.ReadAll(io.LimitReader(response.Body, 1048577))
	if err != nil || len(body) > 1048576 {
		return executor.Response{}, ErrSend
	}
	return executor.Response{StatusCode: response.StatusCode, BodyDigest: digest(body)}, nil
}
func (c *Creator) openTLS(call, dispatch context.Context, network, address string) (net.Conn, error) {
	if c.session.Profile == string(plan.I2PDestinationTLS) {
		if c.dialI2P == nil {
			return nil, ErrSend
		}
		ctx, cancel := context.WithCancel(dispatch)
		defer cancel()
		stop := context.AfterFunc(call, cancel)
		defer stop()
		return c.dialI2P(ctx, network, address)
	}
	var raw net.Conn
	var err error
	switch c.session.Profile {
	case string(plan.DirectMTLS):
		raw, err = (&net.Dialer{Timeout: 5 * time.Second}).DialContext(call, "tcp", address)
	case string(plan.TorExitTLS):
		raw, err = c.route.Dial(dispatch, address, c.dialProxy)
	default:
		return nil, ErrSend
	}
	if err != nil {
		return nil, ErrSend
	}
	conn := tls.Client(raw, c.identity.Clone())
	handshake, cancel := context.WithTimeout(call, 5*time.Second)
	defer cancel()
	if err = conn.HandshakeContext(handshake); err != nil {
		_ = conn.Close()
		return nil, ErrSend
	}
	return conn, nil
}

func digest(data []byte) string {
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:])
}
