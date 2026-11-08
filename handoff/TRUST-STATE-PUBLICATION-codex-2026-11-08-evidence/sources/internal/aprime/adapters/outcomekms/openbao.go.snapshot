// Package outcomekms implements one explicit OpenBao Transit two-contact KMS
// profile. It never loads an outcome private key, follows aliases/redirects,
// discovers credentials, retries a request or changes a key version on failure.
package outcomekms

import (
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"time"

	"pipeline-tool/internal/aprime/adapters/dsse"
	signing "pipeline-tool/internal/aprime/application/outcomesign"
)

// ErrKMS contains no token, credential, private response or sensitive endpoint.
var ErrKMS = errors.New("OpenBao outcome KMS request rejected or unavailable")
var uuid = regexp.MustCompile(`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`)
var name = regexp.MustCompile(`^[a-z0-9][a-z0-9-]{0,62}$`)

// Options is trusted bootstrap only: one literal-IP HTTPS origin, explicit mTLS,
// narrow token, enrolled server ID, mount/key and mandatory immutable version.
// Token is secret input; no environment, local key or cloud credential chain is used.
type Options struct {
	Endpoint, ServerID, Mount, Key string
	Version                        int64
	TLS                            *tls.Config
	Token                          []byte
}

// Client retains one configured provider identity and least-privilege token.
// KeyRef is separately authorized by the root-signed outcome policy.
type Client struct {
	endpoint, reference, mount, key, token string
	version                                int64
	identity                               *tls.Config
}

// New validates explicit authority without network I/O. A default/latest key
// version, URL credential/query/path, insecure TLS or empty token refuses.
func New(o Options) (*Client, error) {
	u, err := url.Parse(o.Endpoint)
	if err != nil || u.Scheme != "https" || net.ParseIP(u.Hostname()) == nil || u.User != nil || u.Path != "" || u.RawPath != "" || u.RawQuery != "" || u.ForceQuery || u.Fragment != "" || u.Opaque != "" || !uuid.MatchString(o.ServerID) || !name.MatchString(o.Mount) || !name.MatchString(o.Key) || o.Version < 1 || o.Version > 2147483647 || o.TLS == nil || o.TLS.InsecureSkipVerify || o.TLS.MinVersion < tls.VersionTLS13 || o.TLS.RootCAs == nil || o.TLS.VerifyConnection == nil || o.TLS.ServerName == "" || len(o.TLS.Certificates) == 0 || len(o.Token) < 12 || len(o.Token) > 4096 || strings.ContainsAny(string(o.Token), "\x00\r\n\t ") {
		return nil, ErrKMS
	}
	if u.Port() != "" {
		p, err := strconv.ParseUint(u.Port(), 10, 16)
		if err != nil || p == 0 {
			return nil, ErrKMS
		}
	}
	ref := "openbao-transit://" + o.ServerID + "/" + o.Mount + "/keys/" + o.Key + "/versions/" + strconv.FormatInt(o.Version, 10)
	return &Client{o.Endpoint, ref, o.Mount, o.Key, string(bytes.Clone(o.Token)), o.Version, o.TLS.Clone()}, nil
}

// KeyRef returns the configured immutable key/version identity, never a provider
// response or an unauthenticated envelope hint.
func (c *Client) KeyRef() string {
	if c == nil {
		return ""
	}
	return c.reference
}

// Sign consumes one marker-backed authorization, reads the exact key version's
// real public SPKI, then signs binary SHA-256(DSSE PAE) with prehashed=true/asn1.
// Recheck follows each successful TLS handshake before HTTP bytes. Every request
// gets at most one dial and no redirects/retries; any mismatch returns no signature.
func (c *Client) Sign(ctx context.Context, command signing.AuthorizedSigning) ([]byte, error) {
	if c == nil {
		return nil, ErrKMS
	}
	wire, recheck, err := command.Claim()
	if err != nil {
		return nil, err
	}
	if wire.KeyRef != c.reference || digest(wire.PublicKeySPKI) != wire.PublicKeyDigest || !strings.HasPrefix(wire.SigningInputDigest, "sha256:") {
		return nil, ErrKMS
	}
	hash, err := hex.DecodeString(strings.TrimPrefix(wire.SigningInputDigest, "sha256:"))
	if err != nil || len(hash) != 32 {
		return nil, ErrKMS
	}
	metadata, err := c.request(ctx, http.MethodGet, "/v1/"+c.mount+"/keys/"+c.key, nil, recheck)
	if err != nil {
		return nil, err
	}
	root, err := objectJSON(metadata)
	if err != nil {
		return nil, err
	}
	data, ok := root["data"].(map[string]any)
	if !ok || data["type"] != "ecdsa-p256" || data["derived"] != false || data["exportable"] != false || data["allow_plaintext_backup"] != false {
		return nil, ErrKMS
	}
	keys, ok := data["keys"].(map[string]any)
	if !ok {
		return nil, ErrKMS
	}
	version, ok := keys[strconv.FormatInt(c.version, 10)].(map[string]any)
	if !ok {
		return nil, ErrKMS
	}
	text, ok := version["public_key"].(string)
	if !ok {
		return nil, ErrKMS
	}
	block, rest := pem.Decode([]byte(text))
	if block == nil || block.Type != "PUBLIC KEY" || len(block.Headers) != 0 || len(bytes.TrimSpace(rest)) != 0 || !bytes.Equal(block.Bytes, wire.PublicKeySPKI) {
		return nil, ErrKMS
	}
	key, err := x509.ParsePKIXPublicKey(block.Bytes)
	pub, ok := key.(*ecdsa.PublicKey)
	if err != nil || !ok || pub.Curve != elliptic.P256() {
		return nil, ErrKMS
	}
	body, err := json.Marshal(struct {
		Input string `json:"input"`
		// OpenBao 2.7.2 accepts the decimal string used by its CLI. A string
		// also permits an exact ACL value; its numeric JSON ACL comparison
		// rejects even equal numbers. Never omit or send the default zero.
		Version    int64  `json:"key_version,string"`
		Hash       string `json:"hash_algorithm"`
		Prehashed  bool   `json:"prehashed"`
		Marshaling string `json:"marshaling_algorithm"`
	}{base64.StdEncoding.EncodeToString(hash), c.version, "sha2-256", true, "asn1"})
	if err != nil {
		return nil, ErrKMS
	}
	response, err := c.request(ctx, http.MethodPost, "/v1/"+c.mount+"/sign/"+c.key+"/sha2-256", body, recheck)
	if err != nil {
		return nil, err
	}
	root, err = objectJSON(response)
	if err != nil {
		return nil, err
	}
	data, ok = root["data"].(map[string]any)
	if !ok {
		return nil, ErrKMS
	}
	signature, ok := data["signature"].(string)
	prefix := "vault:v" + strconv.FormatInt(c.version, 10) + ":"
	if !ok || !strings.HasPrefix(signature, prefix) {
		return nil, ErrKMS
	}
	encoded := strings.TrimPrefix(signature, prefix)
	der, err := base64.StdEncoding.Strict().DecodeString(encoded)
	if err != nil || base64.StdEncoding.EncodeToString(der) != encoded || len(der) < 8 || len(der) > 80 || ctx.Err() != nil {
		return nil, ErrKMS
	}
	return der, nil
}

func (c *Client) request(ctx context.Context, method, path string, body []byte, recheck func(context.Context) error) ([]byte, error) {
	if recheck == nil || ctx.Err() != nil {
		return nil, ErrKMS
	}
	u, _ := url.Parse(c.endpoint)
	port := u.Port()
	if port == "" {
		port = "443"
	}
	expected := net.JoinHostPort(u.Hostname(), port)
	req, err := http.NewRequestWithContext(ctx, method, c.endpoint+path, bytes.NewReader(body))
	if err != nil {
		return nil, ErrKMS
	}
	req.GetBody = nil
	req.Header.Set("X-Vault-Token", c.token)
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("User-Agent", "aprime-outcome-signer/v1")
	once := make(chan struct{}, 1)
	once <- struct{}{}
	transport := &http.Transport{Proxy: nil, DisableKeepAlives: true, DisableCompression: true, MaxConnsPerHost: 1, ForceAttemptHTTP2: false, TLSNextProto: map[string]func(string, *tls.Conn) http.RoundTripper{}, ResponseHeaderTimeout: 5 * time.Second}
	transport.DialTLSContext = func(call context.Context, network, address string) (net.Conn, error) {
		select {
		case <-once:
		default:
			return nil, ErrKMS
		}
		if address != expected {
			return nil, ErrKMS
		}
		raw, err := (&net.Dialer{Timeout: 5 * time.Second}).DialContext(call, "tcp", address)
		if err != nil {
			return nil, ErrKMS
		}
		conn := tls.Client(raw, c.identity.Clone())
		handshake, cancel := context.WithTimeout(call, 5*time.Second)
		defer cancel()
		if conn.HandshakeContext(handshake) != nil {
			_ = conn.Close()
			return nil, ErrKMS
		}
		if err = recheck(call); err != nil {
			_ = conn.Close()
			return nil, err
		}
		return conn, nil
	}
	defer transport.CloseIdleConnections()
	client := &http.Client{Transport: transport, Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}
	response, err := client.Do(req)
	if err != nil {
		return nil, ErrKMS
	}
	defer response.Body.Close()
	data, err := io.ReadAll(io.LimitReader(response.Body, 65537))
	if err != nil || len(data) > 65536 || response.StatusCode != http.StatusOK {
		return nil, ErrKMS
	}
	return data, nil
}

func digest(b []byte) string { d := sha256.Sum256(b); return "sha256:" + hex.EncodeToString(d[:]) }

// objectJSON rejects ambiguity throughout bounded provider metadata. Provider
// extension fields are data, never alternate endpoints, credentials or keys.
func objectJSON(b []byte) (map[string]any, error) {
	if len(b) == 0 || len(b) > 65536 || !dsse.ValidJSONEncoding(b) {
		return nil, ErrKMS
	}
	d := json.NewDecoder(bytes.NewReader(b))
	d.UseNumber()
	v, err := node(d, 0)
	if err != nil {
		return nil, err
	}
	if _, err = d.Token(); err != io.EOF {
		return nil, ErrKMS
	}
	m, ok := v.(map[string]any)
	if !ok {
		return nil, ErrKMS
	}
	return m, nil
}
func node(d *json.Decoder, depth int) (any, error) {
	if depth > 16 {
		return nil, ErrKMS
	}
	t, err := d.Token()
	if err != nil {
		return nil, ErrKMS
	}
	delim, ok := t.(json.Delim)
	if !ok {
		return t, nil
	}
	switch delim {
	case '{':
		m := map[string]any{}
		for d.More() {
			t, err := d.Token()
			k, ok := t.(string)
			if err != nil || !ok || len(m) >= 256 {
				return nil, ErrKMS
			}
			for old := range m {
				if strings.EqualFold(old, k) {
					return nil, ErrKMS
				}
			}
			v, err := node(d, depth+1)
			if err != nil {
				return nil, err
			}
			m[k] = v
		}
		if t, err = d.Token(); err != nil || t != json.Delim('}') {
			return nil, ErrKMS
		}
		return m, nil
	case '[':
		var a []any
		for d.More() {
			if len(a) >= 256 {
				return nil, ErrKMS
			}
			v, err := node(d, depth+1)
			if err != nil {
				return nil, err
			}
			a = append(a, v)
		}
		if t, err = d.Token(); err != nil || t != json.Delim(']') {
			return nil, ErrKMS
		}
		return a, nil
	}
	return nil, ErrKMS
}
