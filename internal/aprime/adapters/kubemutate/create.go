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
	"pipeline-tool/internal/aprime/application/executor"
)

// ErrSend denotes an unavailable/refused call, not NO_EFFECT. The consumed
// marker must remain even when TLS or reading a response failed.
var ErrSend = errors.New("executor: exact Kubernetes call refused or unavailable")

// Creator owns one explicit IP endpoint and cloned mTLS identity. Each Send
// authenticates TLS and rechecks current command authority before writing HTTP.
type Creator struct {
	origin   string
	identity *tls.Config
	session  executor.Session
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
	return &Creator{u.String(), identity, s}, nil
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
	return &Creator{endpoint, identity, s}, nil
}

// Send claims once and returns metadata only. Lost replies, HTTP errors and
// AlreadyExists never trigger retry, SSA fallback or an outcome transition.
func (c *Creator) Send(ctx context.Context, command executor.AuthorizedCommand) (executor.Response, error) {
	if c == nil || c.identity == nil {
		return executor.Response{}, ErrSend
	}
	w, recheck, err := command.Claim()
	if err != nil {
		return executor.Response{}, err
	}
	// Repeat explicit version selection at the last transport boundary. This
	// currently enrolled sender supports v1 only; upstream parsed v2 metadata is
	// not a substitute for a new independently qualified dispatch capability.
	if w.Session != c.session || w.TemplateProfile != executor.TemplateBytesV1 || executorcodec.ValidateCreateProfile(w.TemplateProfile, w) != nil {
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
	request, err := http.NewRequestWithContext(ctx, http.MethodPost, endpoint, bytes.NewReader(w.Body))
	if err != nil {
		return executor.Response{}, ErrSend
	}
	request.GetBody = nil
	request.Header.Set("Content-Type", "application/json")
	request.Header.Set("Accept", "application/json")
	request.Header.Set("User-Agent", "aprime-executor/v1")
	dialOnce := make(chan struct{}, 1)
	dialOnce <- struct{}{}
	transport := &http.Transport{Proxy: nil, DisableKeepAlives: true, DisableCompression: true, MaxConnsPerHost: 1, ForceAttemptHTTP2: false, TLSNextProto: map[string]func(string, *tls.Conn) http.RoundTripper{}, ResponseHeaderTimeout: 5 * time.Second}
	transport.DialTLSContext = func(call context.Context, network, address string) (net.Conn, error) {
		select {
		case <-dialOnce:
		default:
			return nil, ErrSend
		}
		if address != addressExpected {
			return nil, ErrSend
		}
		raw, err := (&net.Dialer{Timeout: 5 * time.Second}).DialContext(call, "tcp", address)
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
		if err = recheck(call); err != nil {
			_ = conn.Close()
			return nil, err
		}
		return conn, nil
	}
	defer transport.CloseIdleConnections()
	client := &http.Client{Transport: transport, Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	response, err := client.Do(request)
	if err != nil {
		return executor.Response{}, ErrSend
	}
	defer response.Body.Close()
	body, err := io.ReadAll(io.LimitReader(response.Body, 1048577))
	if err != nil || len(body) > 1048576 {
		return executor.Response{}, ErrSend
	}
	return executor.Response{StatusCode: response.StatusCode, BodyDigest: digest(body)}, nil
}
func digest(data []byte) string {
	sum := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(sum[:])
}
