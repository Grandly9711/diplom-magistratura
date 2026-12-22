// Package kubeobserve performs one fresh exact Deployment GET with dedicated
// mTLS credentials. It exposes no Kubernetes mutation, discovery or list API.
package kubeobserve

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"net/url"
	"regexp"
	"sort"
	"strings"
	"time"
	"unicode/utf8"

	"pipeline-tool/internal/aprime/adapters/securetls"
	obs "pipeline-tool/internal/aprime/application/observation"
)

// ErrRead signals that the scoped Kubernetes observation could not be obtained in the
// required form. Callers must distinguish a failed read from an authenticated
// observation of absence.
var ErrRead = errors.New("exact Kubernetes observation unavailable")
var targetName = regexp.MustCompile(`^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$`)

const maxResponseBytes = 1048576

// Reader owns a cloned mTLS configuration and fixed URL/target for its lifetime.
// DisableKeepAlives forces the pin/name/chain checks for every observation.
type Reader struct {
	client *http.Client
	origin string
	scope  obs.Scope
}

// New binds the signed endpoint/pin to the same explicit TLS options used by
// the HTTP transport. Mismatched pins or non-HTTPS origins fail before I/O.
func New(endpoint string, options securetls.Options, scope obs.Scope) (*Reader, error) {
	if options.LeafSPKIDigest != scope.LeafSPKIDigest {
		return nil, ErrRead
	}
	identity, err := securetls.New(options)
	if err != nil {
		return nil, ErrRead
	}
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "https" || u.Host == "" || u.User != nil || (u.Path != "" && u.Path != "/") || u.RawQuery != "" || u.Fragment != "" || u.Opaque != "" || identity == nil || identity.InsecureSkipVerify || identity.VerifyConnection == nil || identity.RootCAs == nil || len(identity.Certificates) == 0 {
		return nil, ErrRead
	}
	u.Path = ""
	u.RawPath = ""
	u.Host = strings.ToLower(u.Host)
	if digest([]byte(u.String())) != scope.EndpointDigest || !validTarget(scope) {
		return nil, ErrRead
	}
	transport := &http.Transport{TLSClientConfig: identity.Clone(), Proxy: nil, DisableKeepAlives: true, DisableCompression: true, MaxConnsPerHost: 1, TLSHandshakeTimeout: 5 * time.Second, ResponseHeaderTimeout: 5 * time.Second}
	client := &http.Client{Transport: transport, Timeout: 10 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error { return ErrRead }}
	return &Reader{client, u.String(), scope}, nil
}

func validTarget(scope obs.Scope) bool {
	return targetName.MatchString(scope.Namespace) && len(scope.Namespace) <= 63 && !strings.Contains(scope.Namespace, ".") &&
		targetName.MatchString(scope.Deployment) && len(scope.Deployment) <= 253
}

// Read maps only an authenticated exact-resource Kubernetes Status/404 to
// absent. Timeouts, forbidden, transport errors and other failures return no data.
func (r *Reader) Read(ctx context.Context, q obs.Challenge) (obs.Snapshot, error) {
	if r == nil || q.APIGroup != "apps" || q.APIResource != "deployments" || q.Namespace != r.scope.Namespace || q.Name != r.scope.Deployment || q.EndpointDigest != r.scope.EndpointDigest || q.LeafSPKIDigest != r.scope.LeafSPKIDigest {
		return obs.Snapshot{}, ErrRead
	}
	endpoint := r.origin + "/apis/apps/v1/namespaces/" + url.PathEscape(r.scope.Namespace) + "/deployments/" + url.PathEscape(r.scope.Deployment)
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return obs.Snapshot{}, ErrRead
	}
	request.Header.Set("Accept", "application/json")
	request.Header.Set("User-Agent", "aprime-observation-witness/v1")
	response, err := r.client.Do(request)
	if err != nil {
		return obs.Snapshot{}, ErrRead
	}
	defer response.Body.Close()
	if response.StatusCode != http.StatusOK && response.StatusCode != http.StatusNotFound {
		return obs.Snapshot{}, ErrRead
	}
	media, _, err := mime.ParseMediaType(response.Header.Get("Content-Type"))
	if err != nil || media != "application/json" || response.Header.Get("Content-Encoding") != "" {
		return obs.Snapshot{}, ErrRead
	}
	data, err := io.ReadAll(io.LimitReader(response.Body, maxResponseBytes+1))
	if err != nil {
		return obs.Snapshot{}, ErrRead
	}
	return ParseResponse(response.StatusCode, data, q, time.Now().UTC())
}

// ParseResponse reconstructs factual v1 metadata from retained exact response
// bytes without I/O or an ambient clock. Matching consumers also require the
// response digest and all metadata to agree with the authenticated signed frame.
func ParseResponse(status int, data []byte, q obs.Challenge, observedAt time.Time) (obs.Snapshot, error) {
	if status != http.StatusOK && status != http.StatusNotFound || len(data) == 0 || len(data) > maxResponseBytes || !utf8.Valid(data) || !depthOK(data) || observedAt.IsZero() {
		return obs.Snapshot{}, ErrRead
	}
	object, err := readObject(data, []string{"apiVersion", "kind", "metadata", "reason", "code", "details"})
	if err != nil {
		return obs.Snapshot{}, ErrRead
	}
	if status == http.StatusNotFound {
		details, e := readObject(object["details"], []string{"name", "group", "kind"})
		if e != nil || text(object["apiVersion"]) != "v1" || text(object["kind"]) != "Status" || text(object["reason"]) != "NotFound" || string(object["code"]) != "404" || text(details["name"]) != q.Name || text(details["group"]) != "apps" || text(details["kind"]) != "deployments" {
			return obs.Snapshot{}, ErrRead
		}
		return obs.Snapshot{Presence: "absent", ResponseDigest: digest(data), ObservedAt: observedAt, ResponseBody: bytes.Clone(data)}, nil
	}
	metadata, err := readObject(object["metadata"], []string{"name", "namespace", "uid", "resourceVersion", "generation", "creationTimestamp", "managedFields"})
	if err != nil || text(object["apiVersion"]) != "apps/v1" || text(object["kind"]) != "Deployment" || text(metadata["name"]) != q.Name || text(metadata["namespace"]) != q.Namespace {
		return obs.Snapshot{}, ErrRead
	}
	snapshot := obs.Snapshot{Presence: "present", UID: text(metadata["uid"]), ResourceVersion: text(metadata["resourceVersion"]), ResponseDigest: digest(data), ObservedAt: observedAt, ResponseBody: bytes.Clone(data)}
	if json.Unmarshal(metadata["generation"], &snapshot.Generation) != nil || snapshot.Generation < 1 {
		return obs.Snapshot{}, ErrRead
	}
	if json.Unmarshal(metadata["creationTimestamp"], &snapshot.CreatedAt) != nil || snapshot.CreatedAt.IsZero() || snapshot.UID == "" || len(snapshot.UID) > 1024 || snapshot.ResourceVersion == "" || len(snapshot.ResourceVersion) > 1024 {
		return obs.Snapshot{}, ErrRead
	}
	snapshot.CreatedAt = snapshot.CreatedAt.UTC()
	if raw, ok := metadata["managedFields"]; ok && string(raw) != "null" {
		var fields []json.RawMessage
		if json.Unmarshal(raw, &fields) != nil || len(fields) > 64 {
			return obs.Snapshot{}, ErrRead
		}
		managers := map[string]bool{}
		for _, raw := range fields {
			field, e := readObject(raw, []string{"manager"})
			if e != nil {
				return obs.Snapshot{}, ErrRead
			}
			manager := text(field["manager"])
			if manager == "" || len(manager) > 128 {
				return obs.Snapshot{}, ErrRead
			}
			managers[manager] = true
		}
		for manager := range managers {
			snapshot.Managers = append(snapshot.Managers, manager)
		}
		sort.Strings(snapshot.Managers)
	}
	return snapshot, nil
}
func digest(data []byte) string {
	h := sha256.Sum256(data)
	return "sha256:" + hex.EncodeToString(h[:])
}
func text(raw []byte) string {
	var value string
	if len(raw) == 0 || raw[0] != '"' || json.Unmarshal(raw, &value) != nil {
		return ""
	}
	return value
}
func readObject(data []byte, known []string) (map[string]json.RawMessage, error) {
	decoder := json.NewDecoder(bytes.NewReader(data))
	token, err := decoder.Token()
	if err != nil || token != json.Delim('{') {
		return nil, ErrRead
	}
	result := map[string]json.RawMessage{}
	for decoder.More() {
		token, err = decoder.Token()
		key, ok := token.(string)
		if err != nil || !ok || len(result) >= 256 {
			return nil, ErrRead
		}
		if _, exists := result[key]; exists {
			return nil, ErrRead
		}
		for _, name := range known {
			if key != name && strings.EqualFold(key, name) {
				return nil, ErrRead
			}
		}
		var value json.RawMessage
		if decoder.Decode(&value) != nil {
			return nil, ErrRead
		}
		result[key] = value
	}
	if token, err = decoder.Token(); err != nil || token != json.Delim('}') {
		return nil, ErrRead
	}
	if _, err = decoder.Token(); err != io.EOF {
		return nil, ErrRead
	}
	return result, nil
}
func depthOK(data []byte) bool {
	if !json.Valid(data) {
		return false
	}
	quoted, escaped, depth := false, false, 0
	for _, b := range data {
		if quoted {
			if escaped {
				escaped = false
			} else if b == '\\' {
				escaped = true
			} else if b == '"' {
				quoted = false
			}
			continue
		}
		switch b {
		case '"':
			quoted = true
		case '{', '[':
			depth++
			if depth > 64 {
				return false
			}
		case '}', ']':
			depth--
		}
	}
	return true
}
