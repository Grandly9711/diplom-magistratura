package main

import (
	"bytes"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"testing"
)

// Invalid authority profiles must fail before an API request or a receipt.
func TestRejectAmbiguousRetainProfile(t *testing.T) {
	for _, value := range []string{
		`{"Version":"aprime-secureworkload-retain/v1","Kubeconfig":"ambient"}`,
		`{"Version":"old","Version":"aprime-secureworkload-retain/v1"}`,
		`{"Version":"aprime-secureworkload-retain/v1","API":{"CredentialDigest":"same"},"Database":{"CredentialDigest":"same"}}`,
	} {
		path := filepath.Join(t.TempDir(), "profile.json")
		if err := os.WriteFile(path, []byte(value), 0600); err != nil {
			t.Fatal(err)
		}
		var out bytes.Buffer
		if err := watch(t.Context(), path, &out); err == nil || out.Len() != 0 {
			t.Fatalf("accepted malformed profile or emitted a receipt: %v", err)
		}
	}
}

// replyTransport supplies an HTTP response from a test callback and lets the transport
// tests inspect which Retain API requests reach the underlying client.
type replyTransport func(*http.Request) (*http.Response, error)

func (f replyTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

// Check the transport before controller-runtime can follow a redirect or send
// through a second origin. The control uses the same client and peer.
func TestRetainTransportConfinesAPIReads(t *testing.T) {
	const peer = "127.0.0.1:8443"
	for _, c := range []struct {
		method, url       string
		status, wantCalls int
		pass              bool
	}{
		{"GET", "https://" + peer + "/enrolled", 200, 1, true},
		{"GET", "https://" + peer + "/enrolled", 302, 1, false},
		{"GET", "https://127.0.0.1:8444/other", 200, 0, false},
		{"GET", "http://" + peer + "/enrolled", 200, 0, false},
		{"PUT", "https://" + peer + "/enrolled", 200, 0, false},
	} {
		calls := 0
		client := http.Client{Transport: apiReader{peer, replyTransport(func(*http.Request) (*http.Response, error) {
			calls++
			return &http.Response{StatusCode: c.status, Header: http.Header{"Location": []string{"https://127.0.0.1:8444/other"}}, Body: io.NopCloser(bytes.NewReader(nil))}, nil
		})}}
		req, err := http.NewRequestWithContext(t.Context(), c.method, c.url, nil)
		if err != nil {
			t.Fatal(err)
		}
		res, err := client.Do(req)
		if res != nil {
			res.Body.Close()
		}
		if (err == nil) != c.pass || calls != c.wantCalls {
			t.Errorf("%s %s status %d: calls=%d, error=%v", c.method, c.url, c.status, calls, err)
		}
	}
}

func TestFinalizerTransportConfinesPatch(t *testing.T) {
	const peer = "127.0.0.1:8443"
	const path = "/apis/aprime.example.test/v1alpha1/namespaces/test-ns/secureworkloads/release"
	const patch = "application/json-patch+json"
	for _, test := range []struct {
		name, url, contentType string
		status, calls          int
		pass                   bool
	}{
		{"enrolled", "https://" + peer + path, patch, 200, 1, true},
		{"status subresource", "https://" + peer + path + "/status", patch, 200, 0, false},
		{"other name", "https://" + peer + path + "-new", patch, 200, 0, false},
		{"other peer", "https://127.0.0.1:8444" + path, patch, 200, 0, false},
		{"unencrypted", "http://" + peer + path, patch, 200, 0, false},
		{"merge", "https://" + peer + path, "application/merge-patch+json", 200, 0, false},
		{"redirect", "https://" + peer + path, patch, 307, 1, false},
	} {
		t.Run(test.name, func(t *testing.T) {
			calls := 0
			base := replyTransport(func(*http.Request) (*http.Response, error) {
				calls++
				return &http.Response{StatusCode: test.status, Body: http.NoBody}, nil
			})
			req, err := http.NewRequestWithContext(t.Context(), http.MethodPatch, test.url, http.NoBody)
			if err != nil {
				t.Fatal(err)
			}
			req.Header.Set("Content-Type", test.contentType)
			resp, err := (finalizerTransport{apiReader{peer, base}, path}).RoundTrip(req)
			if resp != nil {
				resp.Body.Close()
			}
			if (err == nil) != test.pass || calls != test.calls {
				t.Fatalf("calls = %d, error = %v", calls, err)
			}
		})
	}
}
