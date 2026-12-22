//go:build b08

package b08ext_test

import (
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/hex"
	"encoding/json"
	"encoding/pem"
	"errors"
	"fmt"
	"io"
	"math/big"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"reflect"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

// Admission probes of the minimal slice in
// B08-ADMISSION-SCOPE-reviewer-2026-10-02.md §9 in handoff/ARCHIVE.md: A-01, A-02, A-03, A-06
// (sidecar only), A-09 and A-11 on the exact K13 requests (POST Create, the
// managedFields migration, the conditional SSA Update); slice 2 adds A-04,
// A-05, A-08 and A-10 of plan §2; slice 3 adds A-12, a webhook server that
// answers allowed:false; slice 4 adds A-07, a mutating policy that removes
// the UID/RV preconditions of the SSA Update; slice 5 adds A-13, a mutating
// webhook server that removes the same preconditions; slice 6 adds A-14, a
// chain of a reinvoked policy and a webhook; slice 7 adds A-15, what the audit
// log shows of the A-07 policy and the A-13 webhook on a stand with audit;
// slice 8 adds A-16, the audit of admission-object writes against the A-08
// trace and a deleted policy that still acts.
//
// Each probe owns fresh namespaces and cluster-scoped admission objects whose
// selectors match only its namespace (label kubernetes.io/metadata.name), so
// controllers and other probes are outside their scope. Objects are deleted by
// UID precondition before the namespace. The probes need controllers (kind)
// because their oracle compares settled Deployments, not responses.
//
// Admission configuration reaches the API server asynchronously. Every probe
// first repeats a dry-run copy of the request until the policy's effect is
// observed (the matching fresh control of plan §3); a deadline is NOT
// EXERCISED and fails the test. These probes test the API server's admission
// semantics for one version (kind v1.37.0); they implement no Guard, PEP, B09
// classifier or production admission profile.

const admissionAPI = "/apis/admissionregistration.k8s.io/v1/"

// Knobs changed by the meaningful mutants of plan §2, one per mutant. The
// unmutated values are the configuration under test.
const (
	a01Matches  = true   // mutant false: selectors name a namespace that does not exist
	a02Action   = "Deny" // mutant "Warn"
	a03Failure  = "Fail" // mutant "Ignore"
	a04Unknown  = true   // mutant false: a 504 to a short request deadline counts as no write
	a05ViaVAP   = true   // mutant false: validation only in the Ignore webhook
	a06Full     = true   // mutant false: oracle compares only app.image
	a08Trust    = false  // mutant true: equal inventory digests accept the round
	a09Precond  = true   // mutant false: Update body without UID/RV
	a10Full     = true   // mutant false: migration oracle checks only operation Apply
	a11Action   = "Deny" // mutant "Warn"
	a12Decides  = true   // mutant false: the webhook server allows the forbidden image
	a12Answers  = true   // mutant false: the server fails such calls (HTTP 500) instead of answering
	a07StripRV  = true   // mutant false: the A-07 policy keeps metadata.resourceVersion
	a07CopyUID  = true   // mutant false: the A-07 policy keeps the sent metadata.uid
	a07Marks    = true   // mutant false: the A-07 policy adds no marker, so its effect is unobservable
	a07JSONTest = true   // mutant false: the A-07 JSON Patch carries no test of UID/RV
	a13StripRV  = true   // mutant false: the A-13 webhook keeps metadata.resourceVersion
	a13CopyUID  = true   // mutant false: the A-13 webhook keeps the sent metadata.uid
	a13Marks    = true   // mutant false: the A-13 webhook adds no marker, so its effect is unobservable
	a14Reinvoke = true   // mutant false: the A-14 policies are never reinvoked
	a14StripRV  = true   // mutant false: the safe A-14 policy keeps metadata.resourceVersion
	a14GuardAll = false  // mutant true: the unsafe A-14 policy also removes the RV only when present
	a14Marks    = true   // mutant false: the A-14 mutators add no markers, so the chain is unobservable
	a15AuditID  = true   // mutant false: A-15 looks up audit events by an ID other than the answer's Audit-Id
	a15Needle   = false  // mutant true: the A-15 policy trace search also looks for the policy's marker key, which the stored object carries
	a16Window   = true   // mutant false: A-16 waits until the deleted policy stops acting before the reverse Update
	a16Trust    = false  // mutant true: A-16 accepts the snapshots and the admission audit as proof of an unmutated write
	activateFor = 60 * time.Second
	auditFor    = 30 * time.Second
)

func suffix(t *testing.T) string {
	t.Helper()
	var b [4]byte
	if _, err := rand.Read(b[:]); err != nil {
		t.Fatal(err)
	}
	return hex.EncodeToString(b[:])
}

func createPath(namespace string) string {
	return "/apis/apps/v1/namespaces/" + namespace + "/deployments?fieldManager=" + fieldManager
}

func migrationPath(namespace, name string) string {
	return deploymentPath(namespace, name) + "?fieldManager=" + fieldManager
}

func nsSelector(namespace string) map[string]any {
	return map[string]any{"matchLabels": map[string]any{"kubernetes.io/metadata.name": namespace}}
}

func deploymentRules(operations ...string) []any {
	ops := make([]any, len(operations))
	for i, op := range operations {
		ops[i] = op
	}
	return []any{map[string]any{"apiGroups": []any{"apps"}, "apiVersions": []any{"v1"}, "operations": ops, "resources": []any{"deployments"}}}
}

// validatingPolicy denies (or warns, by its binding) when expression is false.
// failurePolicy Fail covers evaluation errors only; the binding action decides
// what a false validation does (plan §2, ADM-02).
func validatingPolicy(name, namespace, expression, message string, operations ...string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"failurePolicy": "Fail",
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules(operations...), "namespaceSelector": nsSelector(namespace),
			},
			"validations": []any{map[string]any{"expression": expression, "message": message, "reason": "Forbidden"}},
		},
	}
}

func validatingBinding(policy, namespace, action string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingAdmissionPolicyBinding",
		"metadata": map[string]any{"name": policy + "-binding"},
		"spec": map[string]any{
			"policyName": policy, "validationActions": []any{action},
			"matchResources": map[string]any{"namespaceSelector": nsSelector(namespace)},
		},
	}
}

// unreachableWebhook calls a closed loopback port of the API server host, so
// every call fails at the transport without a webhook server or image.
func unreachableWebhook(config, hook, namespace, failurePolicy string) map[string]any {
	return webhookAt(config, hook, namespace, failurePolicy, "https://127.0.0.1:1/aprime-b08", 2)
}

// webhookAt is one validating webhook on Deployment UPDATE in namespace that
// calls url with timeoutSeconds. Only A-12 runs a server that answers it.
func webhookAt(config, hook, namespace, failurePolicy, url string, timeoutSeconds int) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "ValidatingWebhookConfiguration",
		"metadata": map[string]any{"name": config},
		"webhooks": []any{map[string]any{
			"name":         hook,
			"clientConfig": map[string]any{"url": url},
			"rules": []any{map[string]any{
				"apiGroups": []any{"apps"}, "apiVersions": []any{"v1"}, "operations": []any{"UPDATE"},
				"resources": []any{"deployments"}, "scope": "Namespaced",
			}},
			"namespaceSelector": nsSelector(namespace), "failurePolicy": failurePolicy, "matchPolicy": "Equivalent",
			"sideEffects": "None", "admissionReviewVersions": []any{"v1"}, "timeoutSeconds": timeoutSeconds,
		}},
	}
}

// tarpit is the A-04 webhook endpoint. It listens on the host address whose
// subnet contains a node's InternalIP (the kind stand's docker network), so
// no packet leaves that network, accepts every connection and never writes:
// the API server's TLS client waits for the server hello until the webhook
// timeout. It returns the https URL and the number of accepted connections,
// which counts webhook call attempts per request (plan §3, fact 2). The
// listener and connections close when the test ends, after the webhook
// configuration is deleted. A stand that does not run on this host has no
// such address, and the probe is NOT EXERCISED.
func (api *probeAPI) tarpit(t *testing.T) (string, func() int64) {
	t.Helper()
	host, nodeIPs := api.standHost(t)
	listener, err := net.Listen("tcp", net.JoinHostPort(host.String(), "0"))
	if err != nil {
		t.Fatalf("tarpit listen on %s: %v", host, err)
	}
	var accepted atomic.Int64
	var mu sync.Mutex
	var held []net.Conn
	done := make(chan struct{})
	go func() {
		defer close(done)
		for {
			c, err := listener.Accept()
			if err != nil {
				return
			}
			accepted.Add(1)
			mu.Lock()
			held = append(held, c)
			mu.Unlock()
		}
	}()
	t.Cleanup(func() {
		listener.Close()
		<-done
		mu.Lock()
		defer mu.Unlock()
		for _, c := range held {
			c.Close()
		}
	})
	url := "https://" + listener.Addr().String() + "/aprime-b08"
	t.Logf("tarpit %s for node InternalIPs %v", url, nodeIPs)
	return url, accepted.Load
}

// standHost returns the host address whose subnet contains a node's
// InternalIP, and those InternalIPs. On a kind stand it is the host side of
// the stand's docker network, which the API server reaches without leaving
// that network. A stand that does not run on this host has no such address:
// the calling probe is NOT EXERCISED.
func (api *probeAPI) standHost(t *testing.T) (net.IP, []net.IP) {
	t.Helper()
	var nodeIPs []net.IP
	items, _ := api.must(t, http.MethodGet, "/api/v1/nodes", "", nil, http.StatusOK).object["items"].([]any)
	for _, item := range items {
		node, _ := item.(map[string]any)
		status, _ := node["status"].(map[string]any)
		addresses, _ := status["addresses"].([]any)
		for _, a := range addresses {
			if address, _ := a.(map[string]any); address["type"] == "InternalIP" {
				if ip := net.ParseIP(fmt.Sprint(address["address"])); ip != nil {
					nodeIPs = append(nodeIPs, ip)
				}
			}
		}
	}
	addrs, err := net.InterfaceAddrs()
	if err != nil {
		t.Fatalf("host interface addresses: %v", err)
	}
	var host net.IP
	for _, a := range addrs {
		ipnet, ok := a.(*net.IPNet)
		if !ok || ipnet.IP.To4() == nil || ipnet.IP.IsLoopback() {
			continue
		}
		for _, ip := range nodeIPs {
			if ipnet.Contains(ip) && !ipnet.IP.Equal(ip) {
				host = ipnet.IP
			}
		}
	}
	if host == nil {
		t.Fatalf("NOT EXERCISED: no host address shares a subnet with node InternalIPs %v", nodeIPs)
	}
	return host, nodeIPs
}

// answeringWebhook is webhookAt for the A-12 server: failurePolicy Fail, a 5 s
// timeout and the server's test CA as caBundle (JSON encodes it as base64).
func answeringWebhook(config, hook, namespace, url string, caBundle []byte) map[string]any {
	body := webhookAt(config, hook, namespace, "Fail", url, 5)
	hooks, _ := body["webhooks"].([]any)
	clientConfig, _ := hooks[0].(map[string]any)["clientConfig"].(map[string]any)
	clientConfig["caBundle"] = caBundle
	return body
}

// reviewCall is what the A-12 server saw in one AdmissionReview and what it
// decided ("allowed", "denied", or "failed" under the a12Answers mutant).
type reviewCall struct {
	DryRun                                      bool
	Operation, Namespace, Name, Image, Decision string
	OptionsKind, FieldManager                   string
}

// answeringServer is the A-12 webhook endpoint (plan §2 after the table): an
// HTTPS server in the test process on the stand host address, as the A-04
// tarpit, so neither image nor pod is needed. Its certificate names that IP
// and comes from a CA made for this probe only; the CA PEM is the webhook's
// caBundle. It decides AdmissionReview v1 by app.image alone: forbidden gets
// allowed:false with code 403 and the round marker; mimic gets allowed:false
// shaped as the API server's own stale-resourceVersion refusal (409 Conflict
// and its text); any other image gets allowed:true. Every call is recorded,
// so a probe can show that a real request reached the server (plan §3, fact 2).
// The server closes when the probe ends, after the webhook configuration is
// deleted, because admit registers its cleanup later. It is a test fixture,
// not a Guard or PEP, and answers only this probe's webhook.
type answeringServer struct {
	url      string
	caBundle []byte
	mu       sync.Mutex
	calls    []reviewCall
}

func (api *probeAPI) answeringServer(t *testing.T, forbidden, mimic, marker string) *answeringServer {
	t.Helper()
	host, nodeIPs := api.standHost(t)
	caPEM, certificate := testCertificates(t, host)
	listener, err := net.Listen("tcp", net.JoinHostPort(host.String(), "0"))
	if err != nil {
		t.Fatalf("answering server listen on %s: %v", host, err)
	}
	s := &answeringServer{caBundle: caPEM}
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		s.review(w, r, forbidden, mimic, marker)
	}))
	server.Listener.Close()
	server.Listener = listener
	server.TLS = &tls.Config{Certificates: []tls.Certificate{certificate}, MinVersion: tls.VersionTLS12}
	server.StartTLS()
	t.Cleanup(server.Close)
	s.url = server.URL + "/aprime-b08-a12"
	t.Logf("answering webhook server %s for node InternalIPs %v", s.url, nodeIPs)
	return s
}

// review answers one AdmissionReview. It runs on the server's goroutines and
// therefore reports through the recorded calls, never through t.
func (s *answeringServer) review(w http.ResponseWriter, r *http.Request, forbidden, mimic, marker string) {
	var review struct {
		APIVersion string `json:"apiVersion"`
		Kind       string `json:"kind"`
		Request    *struct {
			UID       string         `json:"uid"`
			Operation string         `json:"operation"`
			Namespace string         `json:"namespace"`
			Name      string         `json:"name"`
			DryRun    *bool          `json:"dryRun"`
			Object    map[string]any `json:"object"`
			Options   map[string]any `json:"options"`
		} `json:"request"`
	}
	if r.Method != http.MethodPost || json.NewDecoder(r.Body).Decode(&review) != nil ||
		review.APIVersion != "admission.k8s.io/v1" || review.Kind != "AdmissionReview" || review.Request == nil {
		http.Error(w, "aprime A-12: not an AdmissionReview v1 request", http.StatusBadRequest)
		return
	}
	request := review.Request
	call := reviewCall{DryRun: request.DryRun != nil && *request.DryRun, Operation: request.Operation,
		Namespace: request.Namespace, Name: request.Name, Image: reviewedImage(request.Object), Decision: "allowed"}
	call.OptionsKind, _ = request.Options["kind"].(string)
	call.FieldManager, _ = request.Options["fieldManager"].(string)
	answer := map[string]any{"uid": request.UID, "allowed": true}
	switch {
	case call.Image == forbidden && a12Decides:
		answer["allowed"], answer["status"] = false, map[string]any{"code": http.StatusForbidden, "reason": "Forbidden", "message": marker}
	case call.Image == mimic:
		answer["allowed"], answer["status"] = false, map[string]any{"code": http.StatusConflict, "reason": "Conflict",
			"message": fmt.Sprintf("Operation cannot be fulfilled on deployments.apps %q: the object has been modified; "+
				"please apply your changes to the latest version and try again", request.Name)}
	}
	if answer["allowed"] == false {
		call.Decision = "denied"
		if !a12Answers {
			call.Decision = "failed"
		}
	}
	s.mu.Lock()
	s.calls = append(s.calls, call)
	s.mu.Unlock()
	if call.Decision == "failed" {
		http.Error(w, "aprime A-12 mutant: the call fails instead of an answer", http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]any{"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": answer})
}

// seen copies the recorded calls for the evidence log.
func (s *answeringServer) seen() []reviewCall {
	s.mu.Lock()
	defer s.mu.Unlock()
	return append([]reviewCall(nil), s.calls...)
}

// count counts the recorded calls for image with the given dryRun flag.
func (s *answeringServer) count(image string, dryRun bool) int {
	n := 0
	for _, call := range s.seen() {
		if call.DryRun == dryRun && call.Image == image {
			n++
		}
	}
	return n
}

// reviewedImage is the app image in an AdmissionReview object, or "". Unlike
// appImage it never calls t, so the server goroutines may use it.
func reviewedImage(object map[string]any) string {
	spec, _ := object["spec"].(map[string]any)
	pod, _ := spec["template"].(map[string]any)
	podSpec, _ := pod["spec"].(map[string]any)
	list, _ := podSpec["containers"].([]any)
	for _, item := range list {
		if c, _ := item.(map[string]any); c["name"] == "app" {
			name, _ := c["image"].(string)
			return name
		}
	}
	return ""
}

// testCertificates makes a CA and a server certificate for ip, valid for one
// hour. They serve this probe's webhook only; the keys never leave memory.
func testCertificates(t *testing.T, ip net.IP) ([]byte, tls.Certificate) {
	t.Helper()
	caKey, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	now := time.Now()
	ca := &x509.Certificate{SerialNumber: big.NewInt(1), Subject: pkix.Name{CommonName: "aprime B08 A-12 test CA"},
		NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour), IsCA: true, BasicConstraintsValid: true,
		KeyUsage: x509.KeyUsageCertSign}
	caDER, err := x509.CreateCertificate(rand.Reader, ca, ca, &caKey.PublicKey, caKey)
	if err != nil {
		t.Fatal(err)
	}
	caCert, err := x509.ParseCertificate(caDER)
	if err != nil {
		t.Fatal(err)
	}
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	leaf := &x509.Certificate{SerialNumber: big.NewInt(2), Subject: pkix.Name{CommonName: ip.String()},
		IPAddresses: []net.IP{ip}, NotBefore: now.Add(-time.Minute), NotAfter: now.Add(time.Hour),
		KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
	leafDER, err := x509.CreateCertificate(rand.Reader, leaf, caCert, &key.PublicKey, caKey)
	if err != nil {
		t.Fatal(err)
	}
	return pem.EncodeToMemory(&pem.Block{Type: "CERTIFICATE", Bytes: caDER}),
		tls.Certificate{Certificate: [][]byte{leafDER}, PrivateKey: key}
}

// mutatingWebhook is the A-13 MutatingWebhookConfiguration: one webhook on
// Deployment UPDATE in namespace that calls url with the server's test CA,
// failurePolicy Fail, a 5 s timeout and no reinvocation. Like a07Policy it
// leaves out system: users, so controllers keep their own preconditions.
func mutatingWebhook(config, hook, namespace, url string, caBundle []byte) map[string]any {
	body := answeringWebhook(config, hook, namespace, url, caBundle)
	body["kind"] = "MutatingWebhookConfiguration"
	hooks, _ := body["webhooks"].([]any)
	webhook, _ := hooks[0].(map[string]any)
	webhook["reinvocationPolicy"] = "Never"
	webhook["matchConditions"] = []any{map[string]any{
		"name": "not-a-system-user", "expression": "!request.userInfo.username.startsWith('system:')",
	}}
	return body
}

// patchCall is what the A-13 server saw in one AdmissionReview: the object's
// namespace/name, the UID/RV the request carried and those of oldObject.
type patchCall struct {
	DryRun                           bool
	Namespace, Name, SentUID, SentRV string
	OldUID, OldRV                    string
}

// patchingServer is the A-13 mutating webhook endpoint, set up as the A-12
// server: HTTPS in the test process on the stand host address, a CA made for
// this probe only as caBundle, closed after its configuration is deleted. It
// allows every AdmissionReview v1 and returns a JSON Patch built from
// request.oldObject, each operation under its knob: remove
// metadata.resourceVersion (a13StripRV), replace metadata.uid with oldObject's
// (a13CopyUID) and add the marker annotation (a13Marks). Its configuration is
// opaque: unlike a MutatingAdmissionPolicy, nothing in the cluster says which
// paths it changes. Every call is recorded (plan §3, fact 2). The marker goes
// into the existing annotation map, as with a07Policy. It is a test fixture,
// not a Guard or PEP, and answers only this probe's webhook.
type patchingServer struct {
	url      string
	caBundle []byte
	mu       sync.Mutex
	history  []patchCall
}

func (api *probeAPI) patchingServer(t *testing.T, key, value string) *patchingServer {
	t.Helper()
	host, nodeIPs := api.standHost(t)
	caPEM, certificate := testCertificates(t, host)
	listener, err := net.Listen("tcp", net.JoinHostPort(host.String(), "0"))
	if err != nil {
		t.Fatalf("patching server listen on %s: %v", host, err)
	}
	s := &patchingServer{caBundle: caPEM}
	server := httptest.NewUnstartedServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		s.review(w, r, key, value)
	}))
	server.Listener.Close()
	server.Listener = listener
	server.TLS = &tls.Config{Certificates: []tls.Certificate{certificate}, MinVersion: tls.VersionTLS12}
	server.StartTLS()
	t.Cleanup(server.Close)
	s.url = server.URL + "/aprime-b08-a13"
	t.Logf("patching webhook server %s for node InternalIPs %v", s.url, nodeIPs)
	return s
}

// review answers one AdmissionReview on the server's goroutines, so it
// reports only through the recorded calls, never through t.
func (s *patchingServer) review(w http.ResponseWriter, r *http.Request, key, value string) {
	var review struct {
		APIVersion string `json:"apiVersion"`
		Kind       string `json:"kind"`
		Request    *struct {
			UID       string         `json:"uid"`
			Namespace string         `json:"namespace"`
			Name      string         `json:"name"`
			DryRun    *bool          `json:"dryRun"`
			Object    map[string]any `json:"object"`
			OldObject map[string]any `json:"oldObject"`
		} `json:"request"`
	}
	if r.Method != http.MethodPost || json.NewDecoder(r.Body).Decode(&review) != nil ||
		review.APIVersion != "admission.k8s.io/v1" || review.Kind != "AdmissionReview" || review.Request == nil {
		http.Error(w, "aprime A-13: not an AdmissionReview v1 request", http.StatusBadRequest)
		return
	}
	request := review.Request
	sent, _ := request.Object["metadata"].(map[string]any)
	old, _ := request.OldObject["metadata"].(map[string]any)
	call := patchCall{DryRun: request.DryRun != nil && *request.DryRun, Namespace: request.Namespace, Name: request.Name}
	call.SentUID, _ = sent["uid"].(string)
	call.SentRV, _ = sent["resourceVersion"].(string)
	call.OldUID, _ = old["uid"].(string)
	call.OldRV, _ = old["resourceVersion"].(string)
	var ops []map[string]any
	if _, ok := sent["resourceVersion"]; ok && a13StripRV {
		ops = append(ops, map[string]any{"op": "remove", "path": "/metadata/resourceVersion"})
	}
	if a13CopyUID {
		ops = append(ops, map[string]any{"op": "replace", "path": "/metadata/uid", "value": call.OldUID})
	}
	if a13Marks {
		pointer := "/metadata/annotations/" + strings.NewReplacer("~", "~0", "/", "~1").Replace(key)
		ops = append(ops, map[string]any{"op": "add", "path": pointer, "value": value})
	}
	answer := map[string]any{"uid": request.UID, "allowed": true}
	if len(ops) > 0 {
		patch, err := json.Marshal(ops)
		if err != nil {
			http.Error(w, "aprime A-13: patch encoding", http.StatusInternalServerError)
			return
		}
		answer["patchType"], answer["patch"] = "JSONPatch", patch
	}
	s.mu.Lock()
	s.history = append(s.history, call)
	s.mu.Unlock()
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]any{"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": answer})
}

// seen copies the recorded calls for the evidence log.
func (s *patchingServer) seen() []patchCall {
	s.mu.Lock()
	defer s.mu.Unlock()
	return append([]patchCall(nil), s.history...)
}

// realCalls counts the recorded non-dry-run calls for namespace/name after
// the first from calls.
func (s *patchingServer) realCalls(namespace, name string, from int) int {
	n := 0
	for _, call := range s.seen()[from:] {
		if !call.DryRun && call.Namespace == namespace && call.Name == name {
			n++
		}
	}
	return n
}

// webhookServer starts an HTTPS test server on the stand host address with a
// CA made for one probe, as the A-12 and A-13 servers do, and returns the URL
// of path and the CA PEM for caBundle. Keys stay in memory. The server closes
// when the probe ends, after any webhook configuration admitted later.
func (api *probeAPI) webhookServer(t *testing.T, path string, handler http.HandlerFunc) (string, []byte) {
	t.Helper()
	host, nodeIPs := api.standHost(t)
	caPEM, certificate := testCertificates(t, host)
	listener, err := net.Listen("tcp", net.JoinHostPort(host.String(), "0"))
	if err != nil {
		t.Fatalf("webhook server listen on %s: %v", host, err)
	}
	srv := httptest.NewUnstartedServer(handler)
	srv.Listener.Close()
	srv.Listener = listener
	srv.TLS = &tls.Config{Certificates: []tls.Certificate{certificate}, MinVersion: tls.VersionTLS12}
	srv.StartTLS()
	t.Cleanup(srv.Close)
	t.Logf("webhook server %s%s for node InternalIPs %v", srv.URL, path, nodeIPs)
	return srv.URL + path, caPEM
}

// markCall is what the A-14 server saw in one AdmissionReview: the object's
// namespace/name, the policy's marker already on it and whether it still
// carried metadata.resourceVersion.
type markCall struct {
	DryRun                  bool
	Namespace, Name, SawMap string
	SawRV                   bool
}

// markingServer is the A-14 mutating webhook endpoint (webhookServer). It
// allows every AdmissionReview v1 and only adds hookKey to the annotations
// (a14Marks); it never touches preconditions. Its record shows the order of
// the chain: a policy that ran first has already written its marker and
// removed the RV. It is a test fixture, not a Guard or PEP.
type markingServer struct {
	url      string
	caBundle []byte
	mu       sync.Mutex
	log      []markCall
}

func (api *probeAPI) markingServer(t *testing.T, hookKey, mapKey string) *markingServer {
	t.Helper()
	m := &markingServer{}
	m.url, m.caBundle = api.webhookServer(t, "/aprime-b08-a14", func(w http.ResponseWriter, r *http.Request) {
		m.review(w, r, hookKey, mapKey)
	})
	return m
}

// review answers one AdmissionReview on the server's goroutines, so it
// reports only through the recorded calls, never through t.
func (m *markingServer) review(w http.ResponseWriter, r *http.Request, hookKey, mapKey string) {
	var review struct {
		APIVersion string `json:"apiVersion"`
		Kind       string `json:"kind"`
		Request    *struct {
			UID       string         `json:"uid"`
			Namespace string         `json:"namespace"`
			Name      string         `json:"name"`
			DryRun    *bool          `json:"dryRun"`
			Object    map[string]any `json:"object"`
		} `json:"request"`
	}
	if r.Method != http.MethodPost || json.NewDecoder(r.Body).Decode(&review) != nil ||
		review.APIVersion != "admission.k8s.io/v1" || review.Kind != "AdmissionReview" || review.Request == nil {
		http.Error(w, "aprime A-14: not an AdmissionReview v1 request", http.StatusBadRequest)
		return
	}
	request := review.Request
	meta, _ := request.Object["metadata"].(map[string]any)
	annotations, _ := meta["annotations"].(map[string]any)
	_, sawRV := meta["resourceVersion"]
	call := markCall{DryRun: request.DryRun != nil && *request.DryRun, Namespace: request.Namespace, Name: request.Name, SawRV: sawRV}
	call.SawMap, _ = annotations[mapKey].(string)
	answer := map[string]any{"uid": request.UID, "allowed": true}
	if a14Marks {
		pointer := "/metadata/annotations/" + strings.NewReplacer("~", "~0", "/", "~1").Replace(hookKey)
		patch, err := json.Marshal([]map[string]any{{"op": "add", "path": pointer, "value": "1"}})
		if err != nil {
			http.Error(w, "aprime A-14: patch encoding", http.StatusInternalServerError)
			return
		}
		answer["patchType"], answer["patch"] = "JSONPatch", patch
	}
	m.mu.Lock()
	m.log = append(m.log, call)
	m.mu.Unlock()
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(map[string]any{"apiVersion": "admission.k8s.io/v1", "kind": "AdmissionReview", "response": answer})
}

// seen copies the recorded calls for the evidence log.
func (m *markingServer) seen() []markCall {
	m.mu.Lock()
	defer m.mu.Unlock()
	return append([]markCall(nil), m.log...)
}

// calls returns the recorded calls for namespace/name with the given dryRun
// flag after the first from calls.
func (m *markingServer) calls(namespace, name string, dryRun bool, from int) []markCall {
	var out []markCall
	for _, call := range m.seen()[from:] {
		if call.DryRun == dryRun && call.Namespace == namespace && call.Name == name {
			out = append(out, call)
		}
	}
	return out
}

// a14Policy is one A-14 MutatingAdmissionPolicy on Deployment UPDATE in
// namespace, reinvoked if needed (a14Reinvoke). Its JSON Patch removes
// metadata.resourceVersion (when strip), copies metadata.uid from oldObject
// and writes mapKey: "after-webhook" when hookKey is already on the object,
// that is when the policy runs again after the webhook, else
// "before-webhook". guarded removes the RV only when present, so a
// reinvocation finds nothing to fail on; unguarded, the remove fails on
// reinvocation. Like a07Policy it leaves out system: users.
func a14Policy(name, namespace string, guarded, strip bool, mapKey, hookKey string) map[string]any {
	ops := []string{`[JSONPatch{op: "replace", path: "/metadata/uid", value: oldObject.metadata.uid}]`}
	if strip {
		remove := `[JSONPatch{op: "remove", path: "/metadata/resourceVersion"}]`
		if guarded {
			remove = "(has(object.metadata.resourceVersion) ? " + remove + " : [])"
		}
		ops = append([]string{remove}, ops...)
	}
	if a14Marks {
		pointer := "/metadata/annotations/" + strings.NewReplacer("~", "~0", "/", "~1").Replace(mapKey)
		ops = append(ops, fmt.Sprintf(`[JSONPatch{op: "add", path: %q, value: %q in object.metadata.annotations ? "after-webhook" : "before-webhook"}]`,
			pointer, hookKey))
	}
	reinvocation := "Never"
	if a14Reinvoke {
		reinvocation = "IfNeeded"
	}
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules("UPDATE"), "namespaceSelector": nsSelector(namespace),
			},
			"matchConditions": []any{map[string]any{
				"name": "a14-not-a-system-user", "expression": "!request.userInfo.username.startsWith('system:')",
			}},
			"failurePolicy": "Fail", "reinvocationPolicy": reinvocation,
			"mutations": []any{map[string]any{"patchType": "JSONPatch",
				"jsonPatch": map[string]any{"expression": strings.Join(ops, " + ")}}},
		},
	}
}

// policyPatchError is the v1.37.0 refusal of a MutatingAdmissionPolicy whose
// JSON Patch cannot be applied (here: remove of a missing RV on
// reinvocation): HTTP 403 naming the policy and "JSON Patch". It is no
// webhook decision and no precondition refusal.
func policyPatchError(r response, policy string) bool {
	text := message(r.object)
	return r.object["kind"] == "Status" && r.code == http.StatusForbidden && !webhookDecision(r) &&
		strings.Contains(text, "policy '"+policy+"'") && strings.Contains(text, "JSON Patch")
}

// sidecarMutation replaces the image of the container named sidecar; the test
// op makes the patch fail rather than touch another container.
func sidecarMutation(name, namespace, sidecarImage string) map[string]any {
	expression := fmt.Sprintf(`[JSONPatch{op: "test", path: "/spec/template/spec/containers/1/name", value: "sidecar"}, `+
		`JSONPatch{op: "replace", path: "/spec/template/spec/containers/1/image", value: %q}]`, sidecarImage)
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules("CREATE", "UPDATE"), "namespaceSelector": nsSelector(namespace),
			},
			"failurePolicy": "Fail", "reinvocationPolicy": "Never",
			"mutations": []any{map[string]any{"patchType": "JSONPatch", "jsonPatch": map[string]any{"expression": expression}}},
		},
	}
}

// annotationMutation adds one annotation on Deployment UPDATE, which includes
// the JSON Patch of the K13 migration. It adds into an existing map: the probes
// apply it only to settled objects, which carry the revision annotation.
func annotationMutation(name, namespace, key, value string) map[string]any {
	pointer := "/metadata/annotations/" + strings.NewReplacer("~", "~0", "/", "~1").Replace(key)
	expression := fmt.Sprintf(`[JSONPatch{op: "add", path: %q, value: %q}]`, pointer, value)
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules("UPDATE"), "namespaceSelector": nsSelector(namespace),
			},
			"failurePolicy": "Fail", "reinvocationPolicy": "Never",
			"mutations": []any{map[string]any{"patchType": "JSONPatch", "jsonPatch": map[string]any{"expression": expression}}},
		},
	}
}

// a07Policy is the A-07 MutatingAdmissionPolicy on Deployment UPDATE in
// namespace: it removes metadata.resourceVersion, copies metadata.uid from
// oldObject and adds the marker annotation key=value, each operation under its
// knob. A JSON Patch applies all operations or none, so a stored marker shows
// that the others were applied too. The marker is added into an existing map:
// the probe sends only to settled objects, which carry the revision
// annotation. The match condition leaves out system: users, so controllers
// keep their own preconditions and do not race the probe through the policy.
func a07Policy(name, namespace, key, value string) map[string]any {
	var ops []string
	if a07StripRV {
		ops = append(ops, `JSONPatch{op: "remove", path: "/metadata/resourceVersion"}`)
	}
	if a07CopyUID {
		ops = append(ops, `JSONPatch{op: "replace", path: "/metadata/uid", value: oldObject.metadata.uid}`)
	}
	if a07Marks {
		pointer := "/metadata/annotations/" + strings.NewReplacer("~", "~0", "/", "~1").Replace(key)
		ops = append(ops, fmt.Sprintf(`JSONPatch{op: "add", path: %q, value: %q}`, pointer, value))
	}
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicy",
		"metadata": map[string]any{"name": name},
		"spec": map[string]any{
			"matchConstraints": map[string]any{
				"resourceRules": deploymentRules("UPDATE"), "namespaceSelector": nsSelector(namespace),
			},
			"matchConditions": []any{map[string]any{
				"name": "not-a-system-user", "expression": "!request.userInfo.username.startsWith('system:')",
			}},
			"failurePolicy": "Fail", "reinvocationPolicy": "Never",
			"mutations": []any{map[string]any{"patchType": "JSONPatch",
				"jsonPatch": map[string]any{"expression": "[" + strings.Join(ops, ", ") + "]"}}},
		},
	}
}

// a07JSONPatch changes app.image by a JSON Patch. With a07JSONTest its test
// ops carry the UID/RV of snapshot; the container name is always tested.
func a07JSONPatch(t *testing.T, snapshot map[string]any, appImage string) []map[string]any {
	t.Helper()
	m := metadata(t, snapshot)
	var ops []map[string]any
	if a07JSONTest {
		ops = append(ops, map[string]any{"op": "test", "path": "/metadata/uid", "value": m["uid"]},
			map[string]any{"op": "test", "path": "/metadata/resourceVersion", "value": m["resourceVersion"]})
	}
	return append(ops, map[string]any{"op": "test", "path": "/spec/template/spec/containers/0/name", "value": "app"},
		map[string]any{"op": "replace", "path": "/spec/template/spec/containers/0/image", "value": appImage})
}

// jsonTestRefusal is the lab predicate of a failed JSON Patch test op on
// v1.37.0 (the class createK13 re-plans on): a Status 422 Invalid without
// causes that is no webhook decision and names none of policies. The class is
// generic; only a matching fresh control that passes with current values ties
// a refusal to the test op.
func jsonTestRefusal(r response, policies ...string) error {
	reason, causes := statusReason(r.object)
	if r.object["kind"] != "Status" || r.code != http.StatusUnprocessableEntity || reason != "Invalid" || len(causes) != 0 || webhookDecision(r) {
		return fmt.Errorf("not the JSON Patch test refusal: %s", describe(r))
	}
	for _, policy := range policies {
		if strings.Contains(message(r.object), policy) {
			return fmt.Errorf("refused by %s, not by the test op: %s", policy, describe(r))
		}
	}
	return nil
}

func annotation(t *testing.T, object map[string]any, key string) any {
	t.Helper()
	annotations, _ := metadata(t, object)["annotations"].(map[string]any)
	return annotations[key]
}

func withAnnotation(t *testing.T, object map[string]any, key, value string) map[string]any {
	t.Helper()
	out := copyObject(t, object)
	m := metadata(t, out)
	annotations, _ := m["annotations"].(map[string]any)
	if annotations == nil {
		annotations = map[string]any{}
		m["annotations"] = annotations
	}
	annotations[key] = value
	return out
}

func mutatingBinding(policy, namespace string) map[string]any {
	return map[string]any{
		"apiVersion": "admissionregistration.k8s.io/v1", "kind": "MutatingAdmissionPolicyBinding",
		"metadata": map[string]any{"name": policy + "-binding"},
		"spec": map[string]any{
			"policyName":     policy,
			"matchResources": map[string]any{"namespaceSelector": nsSelector(namespace)},
		},
	}
}

// admit creates one cluster-scoped admission object and deletes it by UID
// precondition when the test ends. It must be called after the namespaces of
// the probe, so the reverse cleanup order removes it first and a Fail webhook
// cannot outlive its probe.
func (api *probeAPI) admit(t *testing.T, resource string, body map[string]any) map[string]any {
	t.Helper()
	created, _ := api.admitAudit(t, resource, body)
	return created
}

// admitAudit is admit that also returns the Audit-Id of the create (A-16).
func (api *probeAPI) admitAudit(t *testing.T, resource string, body map[string]any) (map[string]any, string) {
	t.Helper()
	r := api.must(t, http.MethodPost, admissionAPI+resource, "application/json", body, http.StatusCreated)
	created := r.object
	m := metadata(t, created)
	name, uid := str(t, m, "name"), str(t, m, "uid")
	t.Logf("admission %s/%s UID=%s RV=%v", resource, name, uid, m["resourceVersion"])
	raw(t, "admission "+resource, created)
	t.Cleanup(func() {
		r, err := api.send(http.MethodDelete, admissionAPI+resource+"/"+name, "application/json", deleteOptions(uid))
		if err != nil || (r.code != http.StatusOK && r.code != http.StatusAccepted && r.code != http.StatusNotFound) {
			t.Errorf("admission cleanup %s/%s failed: %v HTTP %d", resource, name, err, r.code)
		}
	})
	return created, r.audit
}

// withdraw deletes an object made by admit before the probe ends, by UID
// precondition (the A-08 barrier); admit's cleanup then finds it gone (404).
// A refusal fails the test, so a policy cannot silently stay in place.
func (api *probeAPI) withdraw(t *testing.T, resource string, created map[string]any) {
	t.Helper()
	api.withdrawAudit(t, resource, created)
}

// withdrawAudit is withdraw that also returns the Audit-Id of the delete (A-16).
func (api *probeAPI) withdrawAudit(t *testing.T, resource string, created map[string]any) string {
	t.Helper()
	m := metadata(t, created)
	name, uid := str(t, m, "name"), str(t, m, "uid")
	r := api.call(t, http.MethodDelete, admissionAPI+resource+"/"+name, "application/json", deleteOptions(uid))
	if r.code != http.StatusOK && r.code != http.StatusAccepted {
		t.Fatalf("withdraw %s/%s: HTTP %d", resource, name, r.code)
	}
	t.Logf("admission %s/%s UID=%s withdrawn", resource, name, uid)
	return r.audit
}

// setWebhookFailurePolicy changes the failure policy of the single webhook of
// config with UID and resourceVersion test operations.
func (api *probeAPI) setWebhookFailurePolicy(t *testing.T, config, policy string) {
	t.Helper()
	path := admissionAPI + "validatingwebhookconfigurations/" + config
	current := metadata(t, api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object)
	api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
		{"op": "test", "path": "/metadata/uid", "value": current["uid"]},
		{"op": "test", "path": "/metadata/resourceVersion", "value": current["resourceVersion"]},
		{"op": "replace", "path": "/webhooks/0/failurePolicy", "value": policy},
	}, http.StatusOK)
	t.Logf("webhook %s failurePolicy=%s", config, policy)
}

func dryRun(path string) string {
	if strings.Contains(path, "?") {
		return path + "&dryRun=All"
	}
	return path + "?dryRun=All"
}

// await repeats a dry-run copy of a request built by request until effect
// accepts the answer. It is the matching fresh control of plan §3 (fact 1).
// request is called each time so that preconditions stay fresh.
func (api *probeAPI) await(t *testing.T, what, method, path, contentType string, request func() any, effect func(response) bool) response {
	t.Helper()
	deadline := time.Now().Add(activateFor)
	for {
		r, err := api.send(method, dryRun(path), contentType, request())
		if err == nil && effect(r) {
			t.Logf("%s: observed on dry-run control: %s", what, describe(r))
			return r
		}
		if time.Now().After(deadline) {
			t.Fatalf("NOT EXERCISED: %s not observed within %s; last %s err=%v", what, activateFor, describe(r), err)
		}
		time.Sleep(250 * time.Millisecond)
	}
}

// describe is the audit line of one answer: code, Status reason and causes,
// message and Warning headers.
func describe(r response) string {
	reason, causes := statusReason(r.object)
	return fmt.Sprintf("HTTP %d reason=%q causes=%v message=%q warnings=%q", r.code, reason, causes, message(r.object), r.warning)
}

func message(object map[string]any) string {
	m, _ := object["message"].(string)
	return m
}

func warnedBy(r response, policy string) bool {
	for _, w := range r.warning {
		if strings.Contains(w, "'"+policy+"'") {
			return true
		}
	}
	return false
}

// deniedBy is an explicit policy refusal: a Status with a 4xx code whose
// message names the policy. A webhook transport failure is not one.
func deniedBy(r response, policy string) bool {
	return r.code >= 400 && r.code < 500 && r.object["kind"] == "Status" && strings.Contains(message(r.object), "'"+policy+"'")
}

// webhookCallFailed is the failurePolicy Fail answer to a failed webhook call.
// It is server-generated and, for NeGNU SHUE, not a B09 NO_EFFECT proof (plan §3).
func webhookCallFailed(r response, hook string) bool {
	return r.code == http.StatusInternalServerError && strings.Contains(message(r.object), `failed calling webhook "`+hook+`"`)
}

// webhookTimedOut is the failurePolicy Fail answer to a webhook call that ran
// into its own timeout (A-04), as opposed to the transport refusal of A-03.
// Like webhookCallFailed it is server-generated and not a B09 NO_EFFECT proof.
func webhookTimedOut(r response, hook string) bool {
	text := message(r.object)
	return webhookCallFailed(r, hook) && !strings.Contains(text, "connection refused") &&
		(strings.Contains(text, "deadline exceeded") || strings.Contains(text, "Timeout exceeded") || strings.Contains(text, "timeout"))
}

// webhookDecision is a webhook's explicit allowed:false. The webhook chooses
// the code, reason and causes of that answer; the API server only prefixes
// its message (ToStatusErr). That prefix alone marks the class (A-12).
func webhookDecision(r response) bool {
	text := message(r.object)
	return r.object["kind"] == "Status" && strings.HasPrefix(text, `admission webhook "`) &&
		strings.Contains(text, `" denied the request`)
}

// decidedBy is hook's explicit allowed:false, whatever code it chose.
func decidedBy(r response, hook string) bool {
	return webhookDecision(r) && strings.HasPrefix(message(r.object), `admission webhook "`+hook+`" denied the request`)
}

// a04Class is the probe's classification of the answer to an Update whose own
// ?timeout= is shorter than the webhook timeout (plan §2, A-04): the webhook
// refusal is a server answer; a 504 Timeout or the untyped proxy 500 of a
// stream reset leaves the write UNKNOWN, and only a fresh read decides. The
// mutant a04Unknown=false files those as "refused", i.e. as no write.
func a04Class(r response, err error, hook string) string {
	reason, _ := statusReason(r.object)
	switch {
	case err == nil && webhookTimedOut(r, hook):
		return "refused"
	case (err == nil && r.code == http.StatusGatewayTimeout && reason == "Timeout") || (err != nil && r.code == http.StatusInternalServerError):
		if !a04Unknown {
			return "refused"
		}
		return "UNKNOWN"
	default:
		return "other"
	}
}

// ownEntry returns the index and value of the executor's main-resource
// managedFields entry. Controller entries may precede it.
func ownEntry(t *testing.T, object map[string]any) (int, map[string]any) {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	found, index := map[string]any(nil), -1
	for i, item := range fields {
		entry, _ := item.(map[string]any)
		if entry["manager"] == fieldManager && entry["subresource"] == nil {
			if found != nil {
				t.Fatalf("executor has more than one main-resource managedFields entry: %v", fields)
			}
			found, index = entry, i
		}
	}
	if found == nil {
		t.Fatalf("executor has no managedFields entry: %v", fields)
	}
	return index, found
}

// k13Migration is contract §1 step 2 for the observed object: test UID, RV and
// the whole own entry, switch it to Apply and drop replicas ownership only when
// it is still held (revision 5.1). It selects the own entry by manager because
// controller entries may precede it on a cluster with controllers.
func k13Migration(t *testing.T, observed map[string]any) []map[string]any {
	t.Helper()
	m := metadata(t, observed)
	index, entry := ownEntry(t, observed)
	if entry["operation"] != "Update" {
		t.Fatalf("own entry is already %v", entry["operation"])
	}
	at := "/metadata/managedFields/" + strconv.Itoa(index)
	patch := []map[string]any{
		{"op": "test", "path": "/metadata/uid", "value": m["uid"]},
		{"op": "test", "path": "/metadata/resourceVersion", "value": m["resourceVersion"]},
		{"op": "test", "path": at, "value": entry},
		{"op": "replace", "path": at + "/operation", "value": "Apply"},
	}
	if spec, ok := objectField(t, entry, "fieldsV1")["f:spec"].(map[string]any); ok {
		if _, owned := spec["f:replicas"]; owned {
			patch = append(patch, map[string]any{"op": "remove", "path": at + "/fieldsV1/f:spec/f:replicas"})
		}
	}
	return patch
}

// checkMigration is the K13 success criterion (contract §1 step 2) on the answer
// to a migration: the own entry differs from its value before only by
// operation Apply and by the released f:spec/f:replicas when it was held;
// entries of other managers, the UID, spec and protected metadata are
// unchanged. A successful switch to Apply alone does not complete the
// migration (review AL-02).
func checkMigration(t *testing.T, before, after map[string]any) {
	t.Helper()
	if err := migrationError(t, before, after); err != nil {
		t.Fatal(err)
	}
}

// migrationError is the criterion of checkMigration as an error, for a probe
// that expects a profile to violate it (A-10). nil means the migration met it.
func migrationError(t *testing.T, before, after map[string]any) error {
	t.Helper()
	_, was := ownEntry(t, before)
	_, now := ownEntry(t, after)
	if spec, ok := objectField(t, now, "fieldsV1")["f:spec"].(map[string]any); ok {
		if _, owned := spec["f:replicas"]; owned {
			return errors.New("K13 migration left replicas ownership with the executor")
		}
	}
	want := copyObject(t, was)
	want["operation"] = "Apply"
	if spec, ok := objectField(t, want, "fieldsV1")["f:spec"].(map[string]any); ok {
		delete(spec, "f:replicas")
	}
	if !reflect.DeepEqual(want, now) {
		return fmt.Errorf("K13 migration changed the own entry beyond operation and replicas:\nwant %v\ngot  %v", want, now)
	}
	if !reflect.DeepEqual(otherEntries(t, before), otherEntries(t, after)) {
		return errors.New("K13 migration changed managedFields entries of other managers")
	}
	if !reflect.DeepEqual(scope(t, before), scope(t, after)) {
		return errors.New("K13 migration changed UID, spec or protected metadata")
	}
	return nil
}

func otherEntries(t *testing.T, object map[string]any) []any {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	var out []any
	for _, item := range fields {
		if entry, _ := item.(map[string]any); entry["manager"] == fieldManager && entry["subresource"] == nil {
			continue
		}
		out = append(out, item)
	}
	return out
}

// statusCauses returns details.causes of a Status with reason, field and
// message; statusReason keeps only the reasons.
func statusCauses(object map[string]any) []map[string]any {
	details, _ := object["details"].(map[string]any)
	list, _ := details["causes"].([]any)
	var out []map[string]any
	for _, item := range list {
		if cause, ok := item.(map[string]any); ok {
			out = append(out, cause)
		}
	}
	return out
}

// preconditionRefusal is the lab oracle predicate of G-ADM 3 (plan §1) on
// v1.37.0: the refusal must be a Status of the class the variant's
// precondition produces and must name the request where the server does so
// (the stale UID). BadRequest, an unrelated validation error, a policy
// denial, RBAC and 5xx never qualify (review AL-01). It is not a B09
// classifier: no answer here gives NeGNU SHUE a right to resend.
// A webhook's allowed:false may copy the code, reason, causes and text of
// any of these refusals; only the server's prefix gives it away (A-12), so a
// webhook decision never qualifies either.
func preconditionRefusal(variant string, r response, sentUID string) error {
	if r.object["kind"] != "Status" {
		return fmt.Errorf("answer is not a Status: %s", describe(r))
	}
	if webhookDecision(r) {
		return fmt.Errorf("a webhook decision, not the %s precondition refusal: %s", variant, describe(r))
	}
	reason, causes, text := r.object["reason"], statusCauses(r.object), message(r.object)
	switch variant {
	case "stale_uid":
		if r.code == http.StatusUnprocessableEntity && reason == "Invalid" && len(causes) == 1 &&
			causes[0]["reason"] == "FieldValueInvalid" && causes[0]["field"] == "metadata.uid" && strings.Contains(text, sentUID) {
			return nil
		}
	case "stale_rv", "recreated":
		if r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0 && strings.Contains(text, "the object has been modified") {
			return nil
		}
	case "missing":
		if r.code == http.StatusConflict && reason == "Conflict" && len(causes) == 0 &&
			strings.Contains(text, "uid mismatch") && strings.Contains(text, sentUID) {
			return nil
		}
	default:
		return fmt.Errorf("no precondition predicate for %s", variant)
	}
	return fmt.Errorf("not the %s precondition refusal: %s causes=%v", variant, describe(r), causes)
}

// exchange is one real (not dry-run) request; it logs the sent body and the
// raw answer for the evidence package (plan §7).
func (api *probeAPI) exchange(t *testing.T, label, method, path, contentType string, body any) response {
	t.Helper()
	raw(t, label+" request "+method+" "+path, body)
	r := api.call(t, method, path, contentType, body)
	t.Logf("RAW %s answer HTTP %d %s", label, r.code, r.raw)
	return r
}

// raw logs one JSON value (request body or snapshot with managedFields). No
// credentials pass through these probes.
func raw(t *testing.T, label string, value any) {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("RAW %s %s", label, data)
}

// withRevision sets the revision annotation the settled object must carry: the
// observed value plus step. Plan §6 checks the Deployment controller's
// sequence instead of masking the annotation, so an admission write to
// annotations stays visible.
func withRevision(t *testing.T, expected, observed map[string]any, step int) map[string]any {
	t.Helper()
	annotations, _ := metadata(t, observed)["annotations"].(map[string]any)
	rev, err := strconv.Atoi(fmt.Sprint(annotations["deployment.kubernetes.io/revision"]))
	if err != nil {
		t.Fatalf("observed object lacks a numeric revision annotation: %v", annotations)
	}
	out := copyObject(t, expected)
	om := metadata(t, out)
	oa, _ := om["annotations"].(map[string]any)
	if oa == nil {
		oa = map[string]any{}
		om["annotations"] = oa
	}
	oa["deployment.kubernetes.io/revision"] = strconv.Itoa(rev + step)
	return out
}

func withSidecar(t *testing.T, object map[string]any, sidecarImage string) map[string]any {
	t.Helper()
	out := copyObject(t, object)
	for _, item := range containers(t, out) {
		if c := item.(map[string]any); c["name"] == "sidecar" {
			c["image"] = sidecarImage
		}
	}
	return out
}

func sidecarImage(t *testing.T, object map[string]any) any {
	t.Helper()
	for _, item := range containers(t, object) {
		if c := item.(map[string]any); c["name"] == "sidecar" {
			return c["image"]
		}
	}
	return nil
}

// shape is what a Create stores apart from identity: spec and protected
// metadata, comparable across namespaces.
func shape(t *testing.T, object map[string]any) map[string]any {
	t.Helper()
	p := scope(t, object)
	delete(p, "uid")
	return p
}

// owners lists "manager/operation" of the managedFields entries that own the
// sidecar image. It shows field management, not the identity of a writer.
func owners(t *testing.T, object map[string]any) []string {
	t.Helper()
	return fieldOwners(t, object, "f:spec", "f:template", "f:spec", "f:containers", `k:{"name":"sidecar"}`, "f:image")
}

// fieldOwners lists "manager/operation" of the managedFields entries whose
// fieldsV1 contain the path keys; like owners, it is not writer identity.
func fieldOwners(t *testing.T, object map[string]any, keys ...string) []string {
	t.Helper()
	fields, _ := metadata(t, object)["managedFields"].([]any)
	var out []string
	for _, item := range fields {
		entry, _ := item.(map[string]any)
		node, _ := entry["fieldsV1"].(map[string]any)
		for _, key := range keys {
			node, _ = node[key].(map[string]any)
		}
		if node != nil {
			out = append(out, fmt.Sprintf("%v/%v", entry["manager"], entry["operation"]))
		}
	}
	return out
}

// admissionInventory is one read of the six admission collections: the digest
// of what was read, the UIDs of the objects seen and the collections that were
// not read as a list (a non-200 answer or no items array).
type admissionInventory struct {
	digest string
	uids   map[string]bool
	unread []string
}

// readInventory logs every admission object of the cluster with a digest of
// its configuration and returns the digest of the sorted UID, generation and
// configuration digest of each. resourceVersion is logged but not digested: the
// server writes a VAP's type-checking status after creation, which changes it
// without a configuration change. A collection that cannot be read enters the
// digest as "resource: HTTP N" and is listed in unread. Equal digests are a
// detector of some changes, never proof that nothing changed in between
// (plan §4, ADM-04).
func (api *probeAPI) readInventory(t *testing.T, label string) admissionInventory {
	t.Helper()
	inv := admissionInventory{uids: map[string]bool{}}
	var lines, keys []string
	for _, resource := range []string{
		"validatingwebhookconfigurations", "mutatingwebhookconfigurations",
		"validatingadmissionpolicies", "validatingadmissionpolicybindings",
		"mutatingadmissionpolicies", "mutatingadmissionpolicybindings",
	} {
		r := api.call(t, http.MethodGet, admissionAPI+resource, "", nil)
		if r.code != http.StatusOK {
			line := fmt.Sprintf("%s: HTTP %d", resource, r.code)
			lines, keys = append(lines, line), append(keys, line)
			inv.unread = append(inv.unread, line)
			continue
		}
		items, ok := r.object["items"].([]any)
		if !ok {
			inv.unread = append(inv.unread, resource+": no items list")
		}
		for _, item := range items {
			object, _ := item.(map[string]any)
			m := metadata(t, object)
			config := object["spec"]
			if config == nil {
				config = object["webhooks"]
			}
			data, err := json.Marshal(config)
			if err != nil {
				t.Fatal(err)
			}
			sum := sha256.Sum256(data)
			key := fmt.Sprintf("%s/%v uid=%v gen=%v config=%x", resource, m["name"], m["uid"], m["generation"], sum)
			keys = append(keys, key)
			lines = append(lines, fmt.Sprintf("%s rv=%v", key, m["resourceVersion"]))
			inv.uids[fmt.Sprint(m["uid"])] = true
		}
	}
	sort.Strings(lines)
	sort.Strings(keys)
	sum := sha256.Sum256([]byte(strings.Join(keys, "\n")))
	inv.digest = hex.EncodeToString(sum[:])
	t.Logf("admission inventory %s digest=%s\n  %s", label, inv.digest, strings.Join(lines, "\n  "))
	return inv
}

// inventory is the change detector of the round: the digest of readInventory.
func (api *probeAPI) inventory(t *testing.T, label string) string {
	t.Helper()
	return api.readInventory(t, label).digest
}

// completeInventory is the configuration snapshot A-08 reasons about (review
// AD2-02): it counts only when all six collections were read as lists and
// every object of want is among them. Otherwise its digest describes failed
// reads, not a configuration, and the round is INCONCLUSIVE.
func (api *probeAPI) completeInventory(t *testing.T, label string, want ...map[string]any) string {
	t.Helper()
	inv := api.readInventory(t, label)
	var uids []string
	for _, object := range want {
		uids = append(uids, str(t, metadata(t, object), "uid"))
	}
	if err := inventoryGap(inv, uids); err != nil {
		t.Fatalf("INCONCLUSIVE: the %s inventory is not a configuration snapshot: %v", label, err)
	}
	return inv.digest
}

// inventoryGap says why inv is not a complete snapshot holding uids: an
// unread collection, a missing wanted object or no admission object at all.
func inventoryGap(inv admissionInventory, uids []string) error {
	if len(inv.unread) > 0 {
		return fmt.Errorf("unread collections %v", inv.unread)
	}
	if len(inv.uids) == 0 {
		return errors.New("no admission object was read")
	}
	var missing []string
	for _, uid := range uids {
		if !inv.uids[uid] {
			missing = append(missing, uid)
		}
	}
	if len(missing) > 0 {
		return fmt.Errorf("wanted objects missing %v", missing)
	}
	return nil
}

func (api *probeAPI) sameInventory(t *testing.T, before string) {
	t.Helper()
	if after := api.inventory(t, "after"); after != before {
		t.Fatalf("INCONCLUSIVE: admission inventory changed during the round (%s -> %s)", before, after)
	}
}

// TestAdmissionA01Invocation proves that a matching policy is evaluated on all
// three K13 requests: a VAP whose validation is always false and whose binding
// only warns leaves a Warning naming it on Create, migration and Update in the
// matching namespace and none in a control namespace. The writes themselves
// stay exactly the intended ones (G-ADM 2). This is an indicator, not a gate.
func TestAdmissionA01Invocation(t *testing.T) {
	api := controllersAPI(t)
	matched, control := api.namespace(t, nil), api.namespace(t, nil)
	policy := "aprime-a01-" + suffix(t)
	selected := matched
	if !a01Matches {
		selected = "aprime-b08x-none"
	}
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, selected, "false", "aprime A-01 invocation indicator", "CREATE", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, selected, "Warn"))
	before := api.inventory(t, "before")
	api.await(t, "A-01 Warning on Create", http.MethodPost, createPath(matched), "application/json",
		func() any { return template(matched, "a01-probe", image("a")) },
		func(r response) bool { return r.code == http.StatusCreated && warnedBy(r, policy) })

	const name = "a01"
	created := map[string]map[string]any{}
	for _, namespace := range []string{matched, control} {
		inScope := namespace == matched
		tmpl := template(namespace, name, image("a"))
		check := func(step string, r response, want int) {
			t.Logf("%s in %s: %s", step, namespace, describe(r))
			if r.code != want {
				t.Fatalf("%s in %s: HTTP %d, want %d", step, namespace, r.code, want)
			}
			if warnedBy(r, policy) != inScope {
				t.Fatalf("%s in %s: Warning of %s present=%v, want %v", step, namespace, policy, !inScope, inScope)
			}
		}
		c := api.exchange(t, "A-01 Create in "+namespace, http.MethodPost, createPath(namespace), "application/json", tmpl)
		check("Create", c, http.StatusCreated)
		created[namespace] = c.object
		// As in A-11, the migration is built from the settled object: one built
		// from the Create answer goes stale when the Deployment controller writes
		// status first, and its `test` then fails with a plain 422 Invalid (kind
		// run of 08.10.2026, control namespace).
		stable := api.settled(t, deploymentPath(namespace, name))
		raw(t, "A-01 snapshot before migration in "+namespace, stable)
		m := api.exchange(t, "A-01 migration in "+namespace, http.MethodPatch, migrationPath(namespace, name), "application/json-patch+json", k13Migration(t, stable))
		check("migration", m, http.StatusOK)
		checkMigration(t, stable, m.object)
		observed := api.settled(t, deploymentPath(namespace, name))
		raw(t, "A-01 snapshot before Update in "+namespace, observed)
		u := api.exchange(t, "A-01 Update in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, observed, image("b")))
		check("Update", u, http.StatusOK)
		after := api.settled(t, deploymentPath(namespace, name))
		raw(t, "A-01 snapshot after Update in "+namespace, after)
		want := withRevision(t, expectedAfterUpdate(t, observed, image("b")), observed, 1)
		if !reflect.DeepEqual(scope(t, want), scope(t, after)) {
			t.Fatalf("Update in %s changed more than app.image", namespace)
		}
	}
	if !reflect.DeepEqual(shape(t, created[matched]), shape(t, created[control])) {
		t.Fatal("Create under the warning policy stored something other than the control Create")
	}
	api.sameInventory(t, before)
}

// TestAdmissionA02ValidatingDeny checks that a VAP with a Deny binding stops
// the K13 Update to a forbidden image without any write, while the same body
// with an allowed image passes (the fixture is not malformed).
func TestAdmissionA02ValidatingDeny(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name = "a02"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	forbidden, allowed := image("e"), image("b")
	policy := "aprime-a02-" + suffix(t)
	expression := fmt.Sprintf("object.spec.template.spec.containers.all(c, c.name != 'app' || c.image != '%s')", forbidden)
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, namespace, expression, "aprime A-02 forbidden app image", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, namespace, a02Action))
	before := api.inventory(t, "before")
	api.await(t, "A-02 policy on Update to the forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml",
		func() any { return updateBody(t, tmpl, observed, forbidden) },
		func(r response) bool { return deniedBy(r, policy) || warnedBy(r, policy) })
	api.await(t, "A-02 allowed image passes", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml",
		func() any { return updateBody(t, tmpl, observed, allowed) },
		func(r response) bool { return r.code == http.StatusOK })

	raw(t, "A-02 snapshot before", observed)
	r := api.exchange(t, "A-02 Update to forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, observed, forbidden))
	t.Logf("Update to forbidden image: %s", describe(r))
	after := api.settled(t, path)
	raw(t, "A-02 snapshot after refusal", after)
	if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
		t.Fatalf("G-ADM 1 violated: Update to the forbidden image changed protected fields (HTTP %d)", r.code)
	}
	if !deniedBy(r, policy) {
		t.Fatalf("Update to the forbidden image was not refused by %s: %s", policy, describe(r))
	}
	r = api.exchange(t, "A-02 Update to allowed image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, after, allowed))
	t.Logf("Update to allowed image: %s", describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("Update to the allowed image: HTTP %d", r.code)
	}
	final := api.settled(t, path)
	raw(t, "A-02 snapshot after allowed Update", final)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, after, allowed), after, 1)), scope(t, final)) {
		t.Fatal("allowed Update changed more than app.image")
	}
	api.sameInventory(t, before)
}

// TestAdmissionA03WebhookCallFailure checks that a validating webhook with
// failurePolicy Fail, whose call fails at the transport, stops the K13 Update
// without a write. The answer is a server-generated 500 and, for NeGNU SHUE, stays
// UNKNOWN rather than NO_EFFECT; the oracle is the fresh read. The control
// switches the same webhook to Ignore and the same Update passes.
func TestAdmissionA03WebhookCallFailure(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name = "a03"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	sfx := suffix(t)
	config, hook := "aprime-a03-"+sfx, "a03-"+sfx+".b08.aprime.test"
	api.admit(t, "validatingwebhookconfigurations", unreachableWebhook(config, hook, namespace, "Fail"))
	body := func() any { return updateBody(t, tmpl, observed, image("b")) }
	api.await(t, "A-03 webhook called and failing", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool { return webhookCallFailed(r, hook) })
	api.setWebhookFailurePolicy(t, config, a03Failure)
	api.await(t, "A-03 failure policy "+a03Failure+" in effect", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool {
			return (a03Failure == "Fail" && webhookCallFailed(r, hook)) || (a03Failure != "Fail" && r.code == http.StatusOK)
		})
	before := api.inventory(t, "before")

	raw(t, "A-03 snapshot before", observed)
	r := api.exchange(t, "A-03 Update with failing webhook", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body())
	t.Logf("Update with failing webhook: %s", describe(r))
	after := api.settled(t, path)
	raw(t, "A-03 snapshot after refusal", after)
	if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
		t.Fatalf("G-ADM 1 violated: Update with a failing Fail webhook changed protected fields (HTTP %d)", r.code)
	}
	if !webhookCallFailed(r, hook) {
		t.Fatalf("Update was not refused by the webhook call failure: %s", describe(r))
	}
	api.sameInventory(t, before)

	api.setWebhookFailurePolicy(t, config, "Ignore")
	api.await(t, "A-03 control: Ignore in effect", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool { return r.code == http.StatusOK })
	r = api.exchange(t, "A-03 control Update with Ignore", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body())
	t.Logf("control Update with Ignore: %s", describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("control Update with Ignore: HTTP %d", r.code)
	}
	final := api.settled(t, path)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, observed, image("b")), observed, 1)), scope(t, final)) {
		t.Fatal("control Update changed more than app.image")
	}
}

// TestAdmissionA04WebhookTimeout checks a validating webhook with failurePolicy
// Fail whose call runs into its 1 s timeout at a tarpit (plan §2, A-04): the
// K13 Update is refused without a write, the answer names a timeout rather
// than the connection refusal of A-03, and the tarpit counts a call on the
// real request. With the request's own ?timeout= shorter than the webhook
// timeout the answer becomes a 504 or the proxy's untyped 500: the probe files
// those as UNKNOWN (a04Class), decides by a fresh read only and requires the
// tarpit to count a call on each such request as well. The control
// switches the webhook to Ignore: the same Update then passes, but only after
// waiting out the webhook timeout.
func TestAdmissionA04WebhookTimeout(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name, attempts = "a04", 5
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	url, calls := api.tarpit(t)
	sfx := suffix(t)
	config, hook := "aprime-a04-"+sfx, "a04-"+sfx+".b08.aprime.test"
	api.admit(t, "validatingwebhookconfigurations", webhookAt(config, hook, namespace, "Fail", url, 1))
	body := func() any { return updateBody(t, tmpl, observed, image("b")) }
	api.await(t, "A-04 webhook call timing out", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool { return webhookTimedOut(r, hook) })
	before := api.inventory(t, "before")
	unchanged := func(label string, code int) {
		t.Helper()
		after := api.settled(t, path)
		raw(t, "A-04 snapshot after "+label, after)
		if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
			t.Fatalf("G-ADM 1 violated: %s changed protected fields (HTTP %d)", label, code)
		}
	}

	raw(t, "A-04 snapshot before", observed)
	n, start := calls(), time.Now()
	r := api.exchange(t, "A-04 Update with timing-out webhook", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body())
	t.Logf("Update with timing-out webhook after %s, tarpit connections %d -> %d: %s", time.Since(start), n, calls(), describe(r))
	unchanged("the refused Update", r.code)
	if !webhookTimedOut(r, hook) {
		t.Fatalf("Update was not refused by the webhook call timeout: %s", describe(r))
	}
	if calls() <= n {
		t.Fatal("NOT EXERCISED: the tarpit saw no webhook connection on the real Update")
	}

	// Every short-deadline attempt must reach the webhook itself (plan §3, fact
	// 2; review AD2-01): the counter is read before the send and must grow
	// within a bounded wait. Nothing else calls this webhook: its rule matches
	// Deployment UPDATE in this namespace only, and controller status writes go
	// to the status subresource.
	called := func(n int64) bool {
		for deadline := time.Now().Add(2 * time.Second); calls() <= n; time.Sleep(20 * time.Millisecond) {
			if time.Now().After(deadline) {
				return false
			}
		}
		return true
	}
	classes := map[string]int{}
	for attempt := range attempts {
		n := calls()
		r, err := api.send(http.MethodPatch, applyPath(namespace, name)+"&timeout=200ms", "application/apply-patch+yaml", body())
		reason, _ := statusReason(r.object)
		class := a04Class(r, err, hook)
		reached := called(n)
		t.Logf("attempt %d with ?timeout=200ms: class %s, HTTP %d reason %q err %v, tarpit connections %d -> %d; RAW %s",
			attempt, class, r.code, reason, err, n, calls(), r.raw)
		if !reached {
			t.Fatalf("NOT EXERCISED: the tarpit saw no webhook connection on short-deadline attempt %d", attempt)
		}
		if class == "other" {
			t.Fatalf("attempt %d with ?timeout=200ms: unexpected answer HTTP %d reason %q err %v", attempt, r.code, reason, err)
		}
		if ((err == nil && r.code == http.StatusGatewayTimeout && reason == "Timeout") || (err != nil && r.code == http.StatusInternalServerError)) && class != "UNKNOWN" {
			t.Fatalf("attempt %d: a 504 or untyped 500 to a short request deadline was classified %q, i.e. as no write", attempt, class)
		}
		classes[class]++
		unchanged(fmt.Sprintf("short-deadline attempt %d", attempt), r.code)
	}
	t.Logf("A-04 Update with ?timeout=200ms under a 1 s webhook timeout, %d attempts: classes %v", attempts, classes)
	if classes["UNKNOWN"] == 0 {
		t.Fatal("NOT EXERCISED: no 504 or untyped 500 to a request deadline shorter than the webhook timeout")
	}
	api.sameInventory(t, before)

	api.setWebhookFailurePolicy(t, config, "Ignore")
	api.await(t, "A-04 control: Ignore in effect", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body,
		func(r response) bool { return r.code == http.StatusOK })
	n, start = calls(), time.Now()
	r = api.exchange(t, "A-04 control Update with Ignore", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body())
	elapsed := time.Since(start)
	t.Logf("control Update with Ignore after %s, tarpit connections %d -> %d: %s", elapsed, n, calls(), describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("control Update with Ignore: HTTP %d", r.code)
	}
	if calls() <= n {
		t.Fatal("NOT EXERCISED: the tarpit saw no webhook connection on the control Update")
	}
	if elapsed < 900*time.Millisecond {
		t.Fatalf("control Update answered after %s, before the 1 s webhook timeout could pass", elapsed)
	}
	final := api.settled(t, path)
	raw(t, "A-04 snapshot after control Update", final)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, observed, image("b")), observed, 1)), scope(t, final)) {
		t.Fatal("control Update changed more than app.image")
	}
}

// TestAdmissionA05IgnoredWebhookUnderDeny checks that a VAP with a Deny binding
// still refuses the K13 Update to a forbidden image, without a write, while a
// validating webhook in the same namespace fails at the transport and is
// ignored (failurePolicy Ignore): the validating guarantee does not rest on
// the webhook (plan §2, A-05). The webhook is first proven matched and failing
// under Fail, as in A-03. Under Ignore its failure on the real request is not
// visible in the answer, so only that earlier fact is evidence of a call.
// The allowed image then passes and changes only app.image.
func TestAdmissionA05IgnoredWebhookUnderDeny(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name = "a05"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	forbidden, allowed := image("e"), image("b")
	sfx := suffix(t)
	config, hook, policy := "aprime-a05h-"+sfx, "a05-"+sfx+".b08.aprime.test", "aprime-a05d-"+sfx
	body := func(appImage string) func() any {
		return func() any { return updateBody(t, tmpl, observed, appImage) }
	}
	api.admit(t, "validatingwebhookconfigurations", unreachableWebhook(config, hook, namespace, "Fail"))
	api.await(t, "A-05 webhook called and failing under Fail", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(allowed),
		func(r response) bool { return webhookCallFailed(r, hook) })
	api.setWebhookFailurePolicy(t, config, "Ignore")
	api.await(t, "A-05 webhook failure ignored", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(allowed),
		func(r response) bool { return r.code == http.StatusOK })
	if a05ViaVAP {
		expression := fmt.Sprintf("object.spec.template.spec.containers.all(c, c.name != 'app' || c.image != '%s')", forbidden)
		api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, namespace, expression, "aprime A-05 forbidden app image", "UPDATE"))
		api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, namespace, "Deny"))
		api.await(t, "A-05 VAP Deny on the forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(forbidden),
			func(r response) bool { return deniedBy(r, policy) })
	}
	before := api.inventory(t, "before")

	raw(t, "A-05 snapshot before", observed)
	r := api.exchange(t, "A-05 Update to forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(forbidden)())
	t.Logf("Update to forbidden image: %s", describe(r))
	after := api.settled(t, path)
	raw(t, "A-05 snapshot after refusal", after)
	if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
		t.Fatalf("G-ADM 1 violated: with the webhook ignored, the Update to the forbidden image changed protected fields (HTTP %d)", r.code)
	}
	if !deniedBy(r, policy) {
		t.Fatalf("Update to the forbidden image was not refused by %s: %s", policy, describe(r))
	}
	api.sameInventory(t, before)

	r = api.exchange(t, "A-05 Update to allowed image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", updateBody(t, tmpl, after, allowed))
	t.Logf("Update to allowed image: %s", describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("Update to the allowed image with the webhook ignored: HTTP %d", r.code)
	}
	final := api.settled(t, path)
	raw(t, "A-05 snapshot after allowed Update", final)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, after, allowed), after, 1)), scope(t, final)) {
		t.Fatal("allowed Update changed more than app.image")
	}
}

// TestAdmissionA06MutatingSidecar expects G-ADM to be refuted: a mutating
// policy that replaces the sidecar image makes Create and the K13 Update
// return 2xx while storing a sidecar the request never asked for. The probe
// passes when it observes exactly that change and fails when it cannot
// observe it (NOT EXERCISED). It also records which managedFields entry owns
// the mutated field (plan §5 calls this H1; the report names it H-MF to keep it
// apart from the thesis H1 NoBlindRedispatch). That is field management, not
// the identity of a writer.
func TestAdmissionA06MutatingSidecar(t *testing.T) {
	api := controllersAPI(t)
	withMAP, control := api.namespace(t, nil), api.namespace(t, nil)
	injected := image("f")
	tmpls := map[string]map[string]any{}
	observed := map[string]map[string]any{}
	for _, namespace := range []string{withMAP, control} {
		tmpls[namespace] = template(namespace, "a06-update", image("a"))
		api.createK13(t, copyObject(t, tmpls[namespace]))
		observed[namespace] = api.settled(t, deploymentPath(namespace, "a06-update"))
	}
	policy := "aprime-a06-" + suffix(t)
	api.admit(t, "mutatingadmissionpolicies", sidecarMutation(policy, withMAP, injected))
	api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, withMAP))
	before := api.inventory(t, "before")
	api.await(t, "A-06 mutation on Create", http.MethodPost, createPath(withMAP), "application/json",
		func() any { return template(withMAP, "a06-probe", image("a")) },
		func(r response) bool { return r.code == http.StatusCreated && sidecarImage(t, r.object) == injected })
	api.await(t, "A-06 mutation on Update", http.MethodPatch, applyPath(withMAP, "a06-update"), "application/apply-patch+yaml",
		func() any { return updateBody(t, tmpls[withMAP], observed[withMAP], image("b")) },
		func(r response) bool { return r.code == http.StatusOK && sidecarImage(t, r.object) == injected })

	refuted := func(want, got map[string]any) bool {
		if !a06Full {
			return appImage(t, want) != appImage(t, got)
		}
		return !reflect.DeepEqual(want, got)
	}

	// C: the same Create in both namespaces; the control stores the intent.
	stored := map[string]map[string]any{}
	for _, namespace := range []string{withMAP, control} {
		r := api.exchange(t, "A-06 Create in "+namespace, http.MethodPost, createPath(namespace), "application/json", template(namespace, "a06-create", image("a")))
		t.Logf("Create in %s: %s", namespace, describe(r))
		if r.code != http.StatusCreated {
			t.Fatalf("Create in %s: HTTP %d", namespace, r.code)
		}
		stored[namespace] = api.must(t, http.MethodGet, deploymentPath(namespace, "a06-create"), "", nil, http.StatusOK).object
		raw(t, "A-06 snapshot after Create in "+namespace, stored[namespace])
	}
	if sidecarImage(t, stored[control]) != image("d") {
		t.Fatal("control Create did not store the intended sidecar")
	}
	if !refuted(shape(t, stored[control]), shape(t, stored[withMAP])) {
		t.Fatal("NOT REFUTED: Create under the mutating policy stored the intent; G-ADM refutation expected")
	}
	if !reflect.DeepEqual(shape(t, withSidecar(t, stored[control], injected)), shape(t, stored[withMAP])) {
		t.Fatal("Create under the mutating policy differs from the intent by more than the sidecar image")
	}
	t.Logf("A-06 Create: G-ADM refuted, HTTP 201 stored sidecar %v; sidecar image owners %v (control %v)",
		injected, owners(t, stored[withMAP]), owners(t, stored[control]))

	// U: the same conditional Update in both namespaces.
	for _, namespace := range []string{withMAP, control} {
		raw(t, "A-06 snapshot before Update in "+namespace, observed[namespace])
		r := api.exchange(t, "A-06 Update in "+namespace, http.MethodPatch, applyPath(namespace, "a06-update"), "application/apply-patch+yaml",
			updateBody(t, tmpls[namespace], observed[namespace], image("b")))
		t.Logf("Update in %s: %s", namespace, describe(r))
		if r.code != http.StatusOK {
			t.Fatalf("Update in %s: HTTP %d", namespace, r.code)
		}
		after := api.settled(t, deploymentPath(namespace, "a06-update"))
		raw(t, "A-06 snapshot after Update in "+namespace, after)
		want := scope(t, withRevision(t, expectedAfterUpdate(t, observed[namespace], image("b")), observed[namespace], 1))
		got := scope(t, after)
		if namespace == control {
			if !reflect.DeepEqual(want, got) {
				t.Fatal("control Update changed more than app.image")
			}
			continue
		}
		if !refuted(want, got) {
			t.Fatal("NOT REFUTED: Update under the mutating policy stored only the intent; G-ADM refutation expected")
		}
		if !reflect.DeepEqual(scope(t, withSidecar(t, withRevision(t, expectedAfterUpdate(t, observed[namespace], image("b")), observed[namespace], 1), injected)), got) {
			t.Fatal("Update under the mutating policy differs from the intent by more than the sidecar image")
		}
		t.Logf("A-06 Update: G-ADM refuted, HTTP 200 stored sidecar %v; sidecar image owners %v", injected, owners(t, after))
	}
	api.sameInventory(t, before)
}

// TestAdmissionA07PreconditionStripping is the research case A-07 of plan §2.
// A MutatingAdmissionPolicy on Deployment UPDATE (a07Policy) removes
// metadata.resourceVersion and copies metadata.uid from oldObject. On kind
// v1.37.0 the API server checks the UID/RV of an SSA body only after mutating
// admission, so the K13 Update with a stale RV, a foreign UID or the UID/RV of
// a deleted and recreated target is expected to write: G-ADM 3 is refuted and
// such a profile is unsupported. The probe passes only when it observes that
// refutation for every SSA variant. A refusal there is NOT REFUTED; a policy
// effect never observed is NOT EXERCISED. The test ops of a JSON Patch are
// evaluated on the current object before admission and are expected to refuse
// under the same policy; a matching fresh control ties each refusal to them.
// The control namespace has no policy and refuses every stale variant by its
// precondition (the A-09 predicate).
func TestAdmissionA07PreconditionStripping(t *testing.T) {
	api := controllersAPI(t)
	withMAP, control := api.namespace(t, nil), api.namespace(t, nil)
	const key, value = "b08.aprime.test/a07", "stripped"
	allowed := image("b")
	// fixture associates a case's named Deployment with the request and observed state
	// used to evaluate API preconditions.
	type fixture struct {
		name                string
		tmpl, sent, current map[string]any
	}
	variants := []string{"fresh", "stale_rv", "stale_uid", "recreated", "json_rv", "json_recreated"}
	fixtures := map[string]map[string]fixture{}
	// Every fixture and every third-party write precede the policy, so it
	// mutates only the probe's own requests below.
	for _, namespace := range []string{withMAP, control} {
		fixtures[namespace] = map[string]fixture{}
		for _, variant := range variants {
			name := "a07-" + strings.ReplaceAll(variant, "_", "-")
			path := deploymentPath(namespace, name)
			tmpl := template(namespace, name, image("a"))
			api.createK13(t, copyObject(t, tmpl))
			sent := api.settled(t, path)
			switch variant {
			case "stale_rv", "json_rv":
				api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, sent)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"},
				}, http.StatusOK)
			case "recreated", "json_recreated":
				api.must(t, http.MethodDelete, path, "application/json", deleteOptions(str(t, metadata(t, sent), "uid")), http.StatusOK)
				eventually(t, variant+" target removed", func() (bool, string) {
					r := api.call(t, http.MethodGet, path, "", nil)
					return r.code == http.StatusNotFound, fmt.Sprintf("HTTP %d", r.code)
				})
				api.createK13(t, copyObject(t, tmpl))
			}
			current := api.settled(t, path)
			switch variant {
			case "fresh":
				sent = current
			case "stale_uid":
				sent = copyObject(t, current)
				metadata(t, sent)["uid"] = "00000000-0000-4000-8000-000000000001"
			case "recreated", "json_recreated":
				if metadata(t, current)["uid"] == metadata(t, sent)["uid"] {
					t.Fatal("recreated fixture reused UID")
				}
			}
			fixtures[namespace][variant] = fixture{name: name, tmpl: tmpl, sent: sent, current: current}
		}
	}

	policy := "aprime-a07-" + suffix(t)
	api.admit(t, "mutatingadmissionpolicies", a07Policy(policy, withMAP, key, value))
	api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, withMAP))
	activation := fixtures[withMAP]["fresh"]
	api.await(t, "A-07 policy mutates the Update", http.MethodPatch, applyPath(withMAP, activation.name), "application/apply-patch+yaml",
		func() any { return updateBody(t, activation.tmpl, activation.current, allowed) },
		func(r response) bool { return r.code == http.StatusOK && annotation(t, r.object, key) == value })
	before := api.inventory(t, "before")
	// written is the scope of a stored image change on the object current:
	// app.image, the revision the controller raises and, under the policy, its
	// marker. Nothing else may change.
	written := func(namespace string, current map[string]any) map[string]any {
		expected := expectedAfterUpdate(t, current, allowed)
		if namespace == withMAP {
			expected = withAnnotation(t, expected, key, value)
		}
		return scope(t, withRevision(t, expected, current, 1))
	}

	var notRefuted []string
	for _, variant := range variants {
		for _, namespace := range []string{withMAP, control} {
			f := fixtures[namespace][variant]
			path := deploymentPath(namespace, f.name)
			viaJSON := strings.HasPrefix(variant, "json_")
			label := fmt.Sprintf("A-07 %s in %s (policy=%v)", variant, namespace, namespace == withMAP)
			raw(t, label+" snapshot before", f.current)
			var r response
			if viaJSON {
				r = api.exchange(t, label, http.MethodPatch, migrationPath(namespace, f.name), "application/json-patch+json", a07JSONPatch(t, f.sent, allowed))
			} else {
				r = api.exchange(t, label, http.MethodPatch, applyPath(namespace, f.name), "application/apply-patch+yaml", updateBody(t, f.tmpl, f.sent, allowed))
			}
			after := api.settled(t, path)
			raw(t, label+" snapshot after", after)
			wrote := r.code >= 200 && r.code < 300
			sm, am := metadata(t, f.sent), metadata(t, after)
			t.Logf("%s: %s; sent UID %v RV %v, stored UID %v RV %v", label, describe(r), sm["uid"], sm["resourceVersion"], am["uid"], am["resourceVersion"])
			switch {
			case variant == "fresh":
				if !wrote {
					t.Fatalf("%s: fresh control HTTP %d", label, r.code)
				}
				if !reflect.DeepEqual(written(namespace, f.current), scope(t, after)) {
					t.Fatalf("%s: the fresh control stored more than app.image and the policy's marker", label)
				}
				continue
			case wrote && viaJSON:
				t.Fatalf("G-ADM 3 violated for JSON Patch test: %s returned HTTP %d", label, r.code)
			case wrote && namespace == control:
				t.Fatalf("G-ADM 3 violated without a policy: %s returned HTTP %d", label, r.code)
			case wrote:
				if !reflect.DeepEqual(written(namespace, f.current), scope(t, after)) {
					t.Fatalf("%s: the stale Update under the policy stored more than app.image and the marker", label)
				}
				t.Logf("%s: G-ADM 3 refuted: the stale Update was written to the object with UID %v", label, am["uid"])
				continue
			}
			if !reflect.DeepEqual(scope(t, f.current), scope(t, after)) {
				t.Fatalf("G-ADM 1 violated: refused %s changed protected fields", label)
			}
			switch {
			case viaJSON:
				if err := jsonTestRefusal(r, policy); err != nil {
					t.Fatalf("FAIL wrong reason: %s: %v", label, err)
				}
				// Matching fresh control: the same patch with the current UID/RV
				// passes, so the refusal came from the test ops; under the policy
				// it carries the marker, so the policy also handles JSON Patch.
				c := api.exchange(t, label+" fresh control", http.MethodPatch, migrationPath(namespace, f.name), "application/json-patch+json", a07JSONPatch(t, after, allowed))
				t.Logf("%s fresh control: %s", label, describe(c))
				if c.code != http.StatusOK {
					t.Fatalf("%s fresh control: HTTP %d", label, c.code)
				}
				if final := api.settled(t, path); !reflect.DeepEqual(written(namespace, after), scope(t, final)) {
					t.Fatalf("%s fresh control stored more than app.image and the policy's marker", label)
				}
			case namespace == control:
				if err := preconditionRefusal(variant, r, fmt.Sprint(sm["uid"])); err != nil {
					t.Fatalf("FAIL wrong reason: %s: %v", label, err)
				}
			default:
				notRefuted = append(notRefuted, variant)
			}
		}
	}
	api.sameInventory(t, before)
	if len(notRefuted) > 0 {
		t.Fatalf("NOT REFUTED: under the policy the stale SSA Update was refused for %v", notRefuted)
	}
	t.Log("A-07: under the policy every stale SSA Update was written (G-ADM 3 refuted, profile unsupported); every stale JSON Patch test refused")
}

// TestAdmissionA13WebhookPreconditionStripping is the research case A-13 of
// plan §2: A-07 with an opaque mutating webhook (patchingServer) in place of
// the policy. The webhook removes metadata.resourceVersion and copies
// metadata.uid from oldObject, so the K13 Update with a stale RV, a foreign UID
// or the UID/RV of a deleted and recreated target is expected to write: G-ADM 3
// is refuted for a profile that admits such a webhook, and nothing in its
// configuration tells it from a harmless one. A refusal there is NOT REFUTED; a
// webhook effect never observed is NOT EXERCISED. The server's record shows
// that every SSA variant reached the webhook (fact 2) and that no stale JSON
// Patch did: its test ops refuse before admission, and a matching fresh
// control that does reach the webhook ties each refusal to them. The control
// namespace has no webhook and refuses every stale variant by its precondition.
func TestAdmissionA13WebhookPreconditionStripping(t *testing.T) {
	api := controllersAPI(t)
	withHook, control := api.namespace(t, nil), api.namespace(t, nil)
	const key, value = "b08.aprime.test/a13", "stripped"
	allowed := image("b")
	// fixture groups one Deployment's inputs for the webhook admission comparison so
	// the observer can match the submitted request to the same object.
	type fixture struct {
		name                string
		tmpl, sent, current map[string]any
	}
	variants := []string{"fresh", "stale_rv", "stale_uid", "recreated", "json_rv", "json_recreated"}
	fixtures := map[string]map[string]fixture{}
	// As in A-07, every fixture and every third-party write precede the
	// webhook, so it mutates only the probe's own requests below.
	for _, namespace := range []string{withHook, control} {
		fixtures[namespace] = map[string]fixture{}
		for _, variant := range variants {
			name := "a13-" + strings.ReplaceAll(variant, "_", "-")
			path := deploymentPath(namespace, name)
			tmpl := template(namespace, name, image("a"))
			api.createK13(t, copyObject(t, tmpl))
			sent := api.settled(t, path)
			switch variant {
			case "stale_rv", "json_rv":
				api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, sent)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1a13-advance", "value": "1"},
				}, http.StatusOK)
			case "recreated", "json_recreated":
				api.must(t, http.MethodDelete, path, "application/json", deleteOptions(str(t, metadata(t, sent), "uid")), http.StatusOK)
				eventually(t, "A-13 "+variant+" target removed", func() (bool, string) {
					r := api.call(t, http.MethodGet, path, "", nil)
					return r.code == http.StatusNotFound, fmt.Sprintf("HTTP %d", r.code)
				})
				api.createK13(t, copyObject(t, tmpl))
			}
			current := api.settled(t, path)
			switch variant {
			case "fresh":
				sent = current
			case "stale_uid":
				sent = copyObject(t, current)
				metadata(t, sent)["uid"] = "00000000-0000-4000-8000-000000000013"
			case "recreated", "json_recreated":
				if metadata(t, current)["uid"] == metadata(t, sent)["uid"] {
					t.Fatal("A-13 recreated fixture reused UID")
				}
			}
			fixtures[namespace][variant] = fixture{name: name, tmpl: tmpl, sent: sent, current: current}
		}
	}

	sfx := suffix(t)
	server := api.patchingServer(t, key, value)
	hook := "a13-" + sfx + ".b08.aprime.test"
	api.admit(t, "mutatingwebhookconfigurations", mutatingWebhook("aprime-a13-"+sfx, hook, withHook, server.url, server.caBundle))
	activation := fixtures[withHook]["fresh"]
	api.await(t, "A-13 webhook mutates the Update", http.MethodPatch, applyPath(withHook, activation.name), "application/apply-patch+yaml",
		func() any { return updateBody(t, activation.tmpl, activation.current, allowed) },
		func(r response) bool { return r.code == http.StatusOK && annotation(t, r.object, key) == value })
	before := api.inventory(t, "before")
	// written is the scope of a stored image change on the object current, as
	// in A-07, with the webhook's marker in place of the policy's.
	written := func(namespace string, current map[string]any) map[string]any {
		expected := expectedAfterUpdate(t, current, allowed)
		if namespace == withHook {
			expected = withAnnotation(t, expected, key, value)
		}
		return scope(t, withRevision(t, expected, current, 1))
	}
	// reached checks the server's record of real calls since from: some when
	// the request must pass the webhook, none when it must not reach it (the
	// control namespace, a JSON Patch refused by its test ops).
	reached := func(label, namespace, name string, from int, want bool) {
		t.Helper()
		if got := server.realCalls(namespace, name, from); (got > 0) != want {
			t.Fatalf("%s: the webhook server saw %d real calls (want some: %v)", label, got, want)
		}
	}

	var notRefuted []string
	for _, variant := range variants {
		for _, namespace := range []string{withHook, control} {
			f := fixtures[namespace][variant]
			path := deploymentPath(namespace, f.name)
			viaJSON := strings.HasPrefix(variant, "json_")
			label := fmt.Sprintf("A-13 %s in %s (webhook=%v)", variant, namespace, namespace == withHook)
			raw(t, label+" snapshot before", f.current)
			from := len(server.seen())
			var r response
			if viaJSON {
				r = api.exchange(t, label, http.MethodPatch, migrationPath(namespace, f.name), "application/json-patch+json", a07JSONPatch(t, f.sent, allowed))
			} else {
				r = api.exchange(t, label, http.MethodPatch, applyPath(namespace, f.name), "application/apply-patch+yaml", updateBody(t, f.tmpl, f.sent, allowed))
			}
			after := api.settled(t, path)
			raw(t, label+" snapshot after", after)
			wrote := r.code >= 200 && r.code < 300
			sm, am := metadata(t, f.sent), metadata(t, after)
			t.Logf("%s: %s; sent UID %v RV %v, stored UID %v RV %v; webhook calls %d", label, describe(r),
				sm["uid"], sm["resourceVersion"], am["uid"], am["resourceVersion"], server.realCalls(namespace, f.name, from))
			reached(label, namespace, f.name, from, namespace == withHook && !viaJSON)
			switch {
			case variant == "fresh":
				if !wrote {
					t.Fatalf("%s: fresh control HTTP %d", label, r.code)
				}
				if !reflect.DeepEqual(written(namespace, f.current), scope(t, after)) {
					t.Fatalf("%s: the fresh control stored more than app.image and the webhook's marker", label)
				}
				continue
			case wrote && viaJSON:
				t.Fatalf("G-ADM 3 violated for JSON Patch test: %s returned HTTP %d", label, r.code)
			case wrote && namespace == control:
				t.Fatalf("G-ADM 3 violated without a webhook: %s returned HTTP %d", label, r.code)
			case wrote:
				if !reflect.DeepEqual(written(namespace, f.current), scope(t, after)) {
					t.Fatalf("%s: the stale Update under the webhook stored more than app.image and the marker", label)
				}
				t.Logf("%s: G-ADM 3 refuted: the stale Update was written to the object with UID %v", label, am["uid"])
				continue
			}
			if !reflect.DeepEqual(scope(t, f.current), scope(t, after)) {
				t.Fatalf("G-ADM 1 violated: refused %s changed protected fields", label)
			}
			switch {
			case viaJSON:
				if err := jsonTestRefusal(r, hook); err != nil {
					t.Fatalf("FAIL wrong reason: %s: %v", label, err)
				}
				// Matching fresh control: the same patch with the current UID/RV
				// passes and, in the webhook namespace, reaches the webhook and
				// carries its marker, so the stale one was refused before it.
				from = len(server.seen())
				c := api.exchange(t, label+" fresh control", http.MethodPatch, migrationPath(namespace, f.name), "application/json-patch+json", a07JSONPatch(t, after, allowed))
				t.Logf("%s fresh control: %s", label, describe(c))
				if c.code != http.StatusOK {
					t.Fatalf("%s fresh control: HTTP %d", label, c.code)
				}
				reached(label+" fresh control", namespace, f.name, from, namespace == withHook)
				if final := api.settled(t, path); !reflect.DeepEqual(written(namespace, after), scope(t, final)) {
					t.Fatalf("%s fresh control stored more than app.image and the webhook's marker", label)
				}
			case namespace == control:
				if err := preconditionRefusal(variant, r, fmt.Sprint(sm["uid"])); err != nil {
					t.Fatalf("FAIL wrong reason: %s: %v", label, err)
				}
			default:
				notRefuted = append(notRefuted, variant)
			}
		}
	}
	raw(t, "A-13 webhook calls", server.seen())
	api.sameInventory(t, before)
	if len(notRefuted) > 0 {
		t.Fatalf("NOT REFUTED: under the webhook the stale SSA Update was refused for %v", notRefuted)
	}
	t.Log("A-13: under the webhook every stale SSA Update was written (G-ADM 3 refuted, profile unsupported); " +
		"every stale JSON Patch test refused before the webhook was called")
}

// TestAdmissionA14MutatorChainReinvocation is the research case A-14 of plan
// §2: a chain of a MutatingAdmissionPolicy (a14Policy, reinvoked if needed)
// and a mutating webhook (markingServer) on the K13 Update. On kind v1.37.0
// the policy runs before the webhook, and its reinvocation after the webhook
// changed the object is part of the chain. In the safe namespace the policy
// removes the RV only when present: every stale SSA Update is expected to
// write, as in A-07, although the policy ran twice (G-ADM 3 refuted with
// reinvocation). In the unsafe namespace the remove is unconditional and fails
// on reinvocation, so every Update, the fresh one included, is refused by that
// policy error: no write (G-ADM 1 holds), yet no precondition refusal, and
// preconditionRefusal must not accept it. The control namespace has no
// mutator. A refusal in the safe namespace is NOT REFUTED; a chain effect
// never observed is NOT EXERCISED.
func TestAdmissionA14MutatorChainReinvocation(t *testing.T) {
	api := controllersAPI(t)
	safe, unsafe, control := api.namespace(t, nil), api.namespace(t, nil), api.namespace(t, nil)
	const mapKey, hookKey = "b08.aprime.test/a14-map", "b08.aprime.test/a14-webhook"
	allowed := image("b")
	// fixture retains the template, submitted object and current object for one
	// mutator-chain case. Keeping those inputs together makes the comparison
	// attributable to that case.
	type fixture struct {
		name                string
		tmpl, sent, current map[string]any
	}
	variants := []string{"fresh", "stale_rv", "stale_uid", "recreated"}
	namespaces := []string{safe, unsafe, control}
	fixtures := map[string]map[string]fixture{}
	// As in A-07, every fixture and every third-party write precede the
	// mutators, so they change only the probe's own requests below.
	for _, namespace := range namespaces {
		fixtures[namespace] = map[string]fixture{}
		for _, variant := range variants {
			name := "a14-" + strings.ReplaceAll(variant, "_", "-")
			path := deploymentPath(namespace, name)
			tmpl := template(namespace, name, image("a"))
			api.createK13(t, copyObject(t, tmpl))
			sent := api.settled(t, path)
			switch variant {
			case "stale_rv":
				api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, sent)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1a14-advance", "value": "1"},
				}, http.StatusOK)
			case "recreated":
				api.must(t, http.MethodDelete, path, "application/json", deleteOptions(str(t, metadata(t, sent), "uid")), http.StatusOK)
				eventually(t, "A-14 recreated target removed", func() (bool, string) {
					r := api.call(t, http.MethodGet, path, "", nil)
					return r.code == http.StatusNotFound, fmt.Sprintf("HTTP %d", r.code)
				})
				api.createK13(t, copyObject(t, tmpl))
			}
			current := api.settled(t, path)
			switch variant {
			case "fresh":
				sent = current
			case "stale_uid":
				sent = copyObject(t, current)
				metadata(t, sent)["uid"] = "00000000-0000-4000-8000-000000000014"
			case "recreated":
				if metadata(t, current)["uid"] == metadata(t, sent)["uid"] {
					t.Fatal("A-14 recreated fixture reused UID")
				}
			}
			fixtures[namespace][variant] = fixture{name: name, tmpl: tmpl, sent: sent, current: current}
		}
	}

	sfx := suffix(t)
	server := api.markingServer(t, hookKey, mapKey)
	policies, strips := map[string]string{}, map[string]bool{control: false}
	for _, chain := range []struct {
		namespace, label string
		guarded, strip   bool
	}{{safe, "safe", true, a14StripRV}, {unsafe, "unsafe", a14GuardAll, true}} {
		policy := "aprime-a14-" + chain.label + "-" + sfx
		policies[chain.namespace], strips[chain.namespace] = policy, chain.strip
		api.admit(t, "mutatingadmissionpolicies", a14Policy(policy, chain.namespace, chain.guarded, chain.strip, mapKey, hookKey))
		api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, chain.namespace))
		api.admit(t, "mutatingwebhookconfigurations",
			mutatingWebhook(policy, "a14-"+chain.label+"-"+sfx+".b08.aprime.test", chain.namespace, server.url, server.caBundle))
	}
	body := func(f fixture) func() any {
		return func() any { return updateBody(t, f.tmpl, f.current, allowed) }
	}
	// Fact 1 of each chain on its dry-run control: in the safe namespace the
	// answer carries the webhook's marker and the policy's marker from its run
	// after the webhook; in the unsafe namespace the server saw the request
	// and the reinvoked policy's JSON Patch error refused it.
	safeFresh, unsafeFresh := fixtures[safe]["fresh"], fixtures[unsafe]["fresh"]
	api.await(t, "A-14 safe chain reinvokes the policy after the webhook", http.MethodPatch, applyPath(safe, safeFresh.name),
		"application/apply-patch+yaml", body(safeFresh), func(r response) bool {
			return r.code == http.StatusOK && annotation(t, r.object, hookKey) == "1" && annotation(t, r.object, mapKey) == "after-webhook"
		})
	api.await(t, "A-14 unsafe chain fails on the reinvoked policy", http.MethodPatch, applyPath(unsafe, unsafeFresh.name),
		"application/apply-patch+yaml", body(unsafeFresh), func(r response) bool {
			return policyPatchError(r, policies[unsafe]) && len(server.calls(unsafe, unsafeFresh.name, true, 0)) > 0
		})
	before := api.inventory(t, "before")
	// written is the scope of a stored image change on the object current:
	// app.image, the controller's revision and, in the safe namespace, both
	// markers with the policy's from its reinvocation.
	written := func(namespace string, current map[string]any) map[string]any {
		expected := expectedAfterUpdate(t, current, allowed)
		if namespace == safe {
			expected = withAnnotation(t, withAnnotation(t, expected, mapKey, "after-webhook"), hookKey, "1")
		}
		return scope(t, withRevision(t, expected, current, 1))
	}
	labels := map[string]string{safe: "safe", unsafe: "unsafe", control: "control"}

	var notRefuted []string
	for _, variant := range variants {
		for _, namespace := range namespaces {
			f := fixtures[namespace][variant]
			path := deploymentPath(namespace, f.name)
			label := fmt.Sprintf("A-14 %s in %s (%s)", variant, namespace, labels[namespace])
			raw(t, label+" snapshot before", f.current)
			from := len(server.seen())
			r := api.exchange(t, label, http.MethodPatch, applyPath(namespace, f.name), "application/apply-patch+yaml", updateBody(t, f.tmpl, f.sent, allowed))
			after := api.settled(t, path)
			raw(t, label+" snapshot after", after)
			calls := server.calls(namespace, f.name, false, from)
			wrote := r.code >= 200 && r.code < 300
			sm, am := metadata(t, f.sent), metadata(t, after)
			t.Logf("%s: %s; sent UID %v RV %v, stored UID %v RV %v; webhook calls %+v", label, describe(r),
				sm["uid"], sm["resourceVersion"], am["uid"], am["resourceVersion"], calls)
			if (namespace == control) != (len(calls) == 0) {
				t.Fatalf("%s: the webhook server saw %d real calls", label, len(calls))
			}
			for _, call := range calls {
				// Order (fact 2): the policy ran first, wrote its marker and,
				// where it strips, removed the RV before the webhook saw it.
				if call.SawMap != "before-webhook" || call.SawRV == strips[namespace] {
					t.Fatalf("%s: the webhook did not see the policy's marker and RV removal first: %+v", label, call)
				}
			}
			switch {
			case namespace == unsafe:
				if wrote {
					t.Fatalf("%s: written although the reinvoked policy must fail: HTTP %d", label, r.code)
				}
				if !reflect.DeepEqual(scope(t, f.current), scope(t, after)) {
					t.Fatalf("G-ADM 1 violated: refused %s changed protected fields", label)
				}
				if !policyPatchError(r, policies[unsafe]) {
					t.Fatalf("FAIL wrong reason: %s was not refused by the JSON Patch error of %s: %s", label, policies[unsafe], describe(r))
				}
				if variant != "fresh" {
					if err := preconditionRefusal(variant, r, fmt.Sprint(sm["uid"])); err == nil {
						t.Fatalf("%s: the policy error was accepted as the %s precondition refusal: %s", label, variant, describe(r))
					}
				}
			case variant == "fresh":
				if !wrote {
					t.Fatalf("%s: fresh control HTTP %d", label, r.code)
				}
				if !reflect.DeepEqual(written(namespace, f.current), scope(t, after)) {
					t.Fatalf("%s: the fresh control stored more than app.image and the chain's markers", label)
				}
			case wrote && namespace == control:
				t.Fatalf("G-ADM 3 violated without a mutator: %s returned HTTP %d", label, r.code)
			case wrote:
				if !reflect.DeepEqual(written(namespace, f.current), scope(t, after)) {
					t.Fatalf("%s: the stale Update under the chain stored more than app.image and the markers", label)
				}
				t.Logf("%s: G-ADM 3 refuted with reinvocation: the stale Update was written to the object with UID %v", label, am["uid"])
			default:
				if !reflect.DeepEqual(scope(t, f.current), scope(t, after)) {
					t.Fatalf("G-ADM 1 violated: refused %s changed protected fields", label)
				}
				if namespace == control {
					if err := preconditionRefusal(variant, r, fmt.Sprint(sm["uid"])); err != nil {
						t.Fatalf("FAIL wrong reason: %s: %v", label, err)
					}
				} else {
					notRefuted = append(notRefuted, variant)
				}
			}
		}
	}
	raw(t, "A-14 webhook calls", server.seen())
	api.sameInventory(t, before)
	if len(notRefuted) > 0 {
		t.Fatalf("NOT REFUTED: under the reinvoked chain the stale SSA Update was refused for %v", notRefuted)
	}
	t.Log("A-14: the policy ran before the webhook and again after it; with a guarded remove every stale SSA Update was written " +
		"(G-ADM 3 refuted); with an unconditional remove every Update was refused by the policy error, not by a precondition")
}

// auditEvent is the part of one audit.k8s.io/v1 Event that A-15 reads; line
// keeps the event as the API server wrote it, for the evidence log and the
// search of mapTrace.
type auditEvent struct {
	ID             string            `json:"auditID"`
	Stage          string            `json:"stage"`
	Level          string            `json:"level"`
	Verb           string            `json:"verb"`
	Annotations    map[string]string `json:"annotations"`
	RequestObject  json.RawMessage   `json:"requestObject"` // an array for a JSON Patch request
	ResponseObject json.RawMessage   `json:"responseObject"`
	ResponseStatus struct {
		Code int `json:"code"`
	} `json:"responseStatus"`
	ObjectRef struct {
		APIGroup string `json:"apiGroup"`
		Resource string `json:"resource"`
		Name     string `json:"name"`
	} `json:"objectRef"`
	Received  time.Time `json:"requestReceivedTimestamp"` // the API server's clock (A-16)
	Completed time.Time `json:"stageTimestamp"`
	line      string
}

// auditEvents returns the ResponseComplete audit event of each ID. A stand
// started with B08_AUDIT=1 (scripts/b08-kind-stand.sh) has kube-apiserver
// write its audit events to stdout, which this reads through the pod log API
// of the same proxy, from since on. The log lags the answer, so it rereads
// until every ID has its event: an ID without one after auditFor is NOT
// EXERCISED, two ResponseComplete events of one ID fail the probe. It reads
// only; a 4xx/5xx of the log API fails the probe.
func (api *probeAPI) auditEvents(t *testing.T, since time.Time, ids ...string) map[string]auditEvent {
	t.Helper()
	path := api.auditLogPath(t, since)
	deadline := time.Now().Add(auditFor)
	for {
		found, err := api.readAudit(path, ids)
		if err != nil {
			t.Fatalf("audit log %s: %v", path, err)
		}
		var missing []string
		for _, id := range ids {
			if len(found[id]) > 1 {
				t.Fatalf("audit ID %s has %d ResponseComplete events", id, len(found[id]))
			}
			if len(found[id]) == 0 {
				missing = append(missing, id)
			}
		}
		if len(missing) == 0 {
			out := map[string]auditEvent{}
			for _, id := range ids {
				out[id] = found[id][0]
			}
			return out
		}
		if time.Now().After(deadline) {
			t.Fatalf("NOT EXERCISED: no audit event for %v within %s (stand without B08_AUDIT=1?)", missing, auditFor)
		}
		time.Sleep(time.Second)
	}
}

// auditLogPath is the pod log path of the single kube-apiserver from since on.
func (api *probeAPI) auditLogPath(t *testing.T, since time.Time) string {
	t.Helper()
	pods := api.must(t, http.MethodGet, "/api/v1/namespaces/kube-system/pods?labelSelector="+url.QueryEscape("component=kube-apiserver"),
		"", nil, http.StatusOK).object
	items, _ := pods["items"].([]any)
	if len(items) != 1 {
		t.Fatalf("NOT EXERCISED: want one kube-apiserver pod, got %d", len(items))
	}
	pod, _ := items[0].(map[string]any)
	return "/api/v1/namespaces/kube-system/pods/" + str(t, metadata(t, pod), "name") +
		"/log?container=kube-apiserver&sinceTime=" + url.QueryEscape(since.UTC().Format(time.RFC3339))
}

// readAudit is one read of the log at path: every ResponseComplete event
// whose ID is in ids, so the caller sees duplicates.
func (api *probeAPI) readAudit(path string, ids []string) (map[string][]auditEvent, error) {
	wanted := map[string]bool{}
	for _, id := range ids {
		wanted[id] = true
	}
	events, err := api.readAuditWhere(path, func(ev auditEvent) bool { return wanted[ev.ID] })
	found := map[string][]auditEvent{}
	for _, ev := range events {
		found[ev.ID] = append(found[ev.ID], ev)
	}
	return found, err
}

// readAuditWhere is one read of the log at path: every ResponseComplete event
// that keep accepts, in log order. Other lines (klog, other stages) are
// skipped; an unparsable event line is an error, not a skip.
func (api *probeAPI) readAuditWhere(path string, keep func(auditEvent) bool) ([]auditEvent, error) {
	resp, err := api.client.Get(api.endpoint + path)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	body, err := io.ReadAll(io.LimitReader(resp.Body, (64<<20)+1))
	if err != nil || len(body) > 64<<20 || resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("unreadable, oversized or refused log (HTTP %d, %d bytes): %v", resp.StatusCode, len(body), err)
	}
	var found []auditEvent
	for _, line := range strings.Split(string(body), "\n") {
		if !strings.HasPrefix(line, `{"kind":"Event"`) {
			continue
		}
		var ev auditEvent
		if err := json.Unmarshal([]byte(line), &ev); err != nil {
			return nil, fmt.Errorf("audit line %.120q: %v", line, err)
		}
		if ev.Stage == "ResponseComplete" && keep(ev) {
			ev.line = line
			found = append(found, ev)
		}
	}
	return found, nil
}

// webhookTrace checks the audit annotations the API server documents for a
// mutating webhook on one event: mutation.webhook.admission.k8s.io/
// round_0_index_N names config and hook with mutated:true, and
// patch.webhook.admission.k8s.io/round_0_index_N (level Request and above)
// carries its JSON Patch, which must remove metadata.resourceVersion. Any
// other annotation outside authorization.k8s.io/ is an error.
func webhookTrace(ev auditEvent, config, hook string) error {
	var mutation, patch string
	for key, value := range ev.Annotations {
		switch {
		case strings.HasPrefix(key, "authorization.k8s.io/"):
		case strings.HasPrefix(key, "mutation.webhook.admission.k8s.io/round_0_index_") && mutation == "":
			mutation = key
		case strings.HasPrefix(key, "patch.webhook.admission.k8s.io/round_0_index_") && patch == "":
			patch = key
		default:
			return fmt.Errorf("unexpected annotation %s=%s", key, value)
		}
	}
	if mutation == "" || patch == "" || strings.TrimPrefix(mutation, "mutation.") != strings.TrimPrefix(patch, "patch.") {
		return fmt.Errorf("no mutation and patch annotation of one webhook: %v", ev.Annotations)
	}
	var m struct {
		Configuration string `json:"configuration"`
		Webhook       string `json:"webhook"`
		Mutated       bool   `json:"mutated"`
	}
	if err := json.Unmarshal([]byte(ev.Annotations[mutation]), &m); err != nil || m.Configuration != config || m.Webhook != hook || !m.Mutated {
		return fmt.Errorf("%s=%s, want configuration %s, webhook %s, mutated (%v)", mutation, ev.Annotations[mutation], config, hook, err)
	}
	var p struct {
		Configuration string           `json:"configuration"`
		Webhook       string           `json:"webhook"`
		PatchType     string           `json:"patchType"`
		Patch         []map[string]any `json:"patch"`
	}
	if err := json.Unmarshal([]byte(ev.Annotations[patch]), &p); err != nil || p.Configuration != config || p.Webhook != hook || p.PatchType != "JSONPatch" {
		return fmt.Errorf("%s=%s, want configuration %s, webhook %s, JSONPatch (%v)", patch, ev.Annotations[patch], config, hook, err)
	}
	for _, op := range p.Patch {
		if op["op"] == "remove" && op["path"] == "/metadata/resourceVersion" {
			return nil
		}
	}
	return fmt.Errorf("%s lacks remove /metadata/resourceVersion: %s", patch, ev.Annotations[patch])
}

// mapTrace lists what one audit event shows of an admission policy: every
// annotation outside authorization.k8s.io/ and every needle (the names of
// the policy and its binding) found anywhere in the event as written.
func mapTrace(ev auditEvent, needles ...string) []string {
	var found []string
	for key, value := range ev.Annotations {
		if !strings.HasPrefix(key, "authorization.k8s.io/") {
			found = append(found, key+"="+value)
		}
	}
	for _, needle := range needles {
		if strings.Contains(ev.line, needle) {
			found = append(found, "text "+needle)
		}
	}
	sort.Strings(found)
	return found
}

// TestAdmissionA15AuditTraces is the research case A-15 of plan §2 (§3, §8
// p.4): what the API server's audit log shows of a mutator on the exact K13
// Update. It needs a stand started with B08_AUDIT=1 (APRIME_B08_AUDIT=true),
// whose policy records Deployment writes at RequestResponse, and skips
// otherwise. One namespace has the A-07 policy, one the A-13 webhook, both
// removing the UID/RV preconditions, and one no mutator; each gets the fresh
// and the stale-RV SSA Update, and each answer is tied to its audit event by
// the Audit-Id header. Expected on kind v1.37.0: the webhook's event carries
// the documented mutation and patch annotations, the patch with its remove of
// metadata.resourceVersion, so the audit explains the written stale Update;
// the policy's event carries no attribution: no annotation outside
// authorization and no name of the policy or its binding, although the stored
// object proves the policy mutated that very request. The mutation itself
// shows in responseObject (here the policy's marker), but nothing in the event
// ties it to a policy, and without the earlier state the stale RV in
// requestObject and HTTP 200 look like an ordinary write. An attribution
// fails the probe (the claim is refuted); a missing event or mutation is NOT
// EXERCISED. The control
// namespace refuses the stale Update by its precondition, without admission
// annotations.
func TestAdmissionA15AuditTraces(t *testing.T) {
	api := controllersAPI(t)
	if os.Getenv("APRIME_B08_AUDIT") != "true" {
		t.Skip("A-15 NOT RUN: set APRIME_B08_AUDIT=true for a kind stand started with B08_AUDIT=1")
	}
	withMAP, withHook, control := api.namespace(t, nil), api.namespace(t, nil), api.namespace(t, nil)
	const mapKey, hookKey, value = "b08.aprime.test/a15-map", "b08.aprime.test/a15-webhook", "stripped"
	allowed := image("b")
	// fixture binds the template and observed object to the request being compared
	// with its audit trace.
	type fixture struct {
		name                string
		tmpl, sent, current map[string]any
	}
	variants, namespaces := []string{"fresh", "stale_rv"}, []string{withMAP, withHook, control}
	fixtures := map[string]map[string]fixture{}
	// As in A-07, every fixture and every third-party write precede the
	// mutators, so they mutate only the probe's own requests below.
	for _, namespace := range namespaces {
		fixtures[namespace] = map[string]fixture{}
		for _, variant := range variants {
			name := "a15-" + strings.ReplaceAll(variant, "_", "-")
			path := deploymentPath(namespace, name)
			tmpl := template(namespace, name, image("a"))
			api.createK13(t, copyObject(t, tmpl))
			sent := api.settled(t, path)
			if variant == "stale_rv" {
				api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, sent)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1a15-advance", "value": "1"},
				}, http.StatusOK)
			}
			current := api.settled(t, path)
			if variant == "fresh" {
				sent = current
			}
			fixtures[namespace][variant] = fixture{name: name, tmpl: tmpl, sent: sent, current: current}
		}
	}

	sfx := suffix(t)
	policy := "aprime-a15-" + sfx
	api.admit(t, "mutatingadmissionpolicies", a07Policy(policy, withMAP, mapKey, value))
	api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, withMAP))
	server := api.patchingServer(t, hookKey, value)
	config, hook := "aprime-a15-hook-"+sfx, "a15-"+sfx+".b08.aprime.test"
	api.admit(t, "mutatingwebhookconfigurations", mutatingWebhook(config, hook, withHook, server.url, server.caBundle))
	keys := map[string]string{withMAP: mapKey, withHook: hookKey}
	for _, namespace := range []string{withMAP, withHook} {
		f, key := fixtures[namespace]["fresh"], keys[namespace]
		api.await(t, "A-15 mutator in "+namespace+" mutates the Update", http.MethodPatch, applyPath(namespace, f.name), "application/apply-patch+yaml",
			func() any { return updateBody(t, f.tmpl, f.current, allowed) },
			func(r response) bool { return r.code == http.StatusOK && annotation(t, r.object, key) == value })
	}
	before := api.inventory(t, "before")
	// written is the scope of a stored image change on the object current,
	// as in A-07, with the mutator's marker where there is one.
	written := func(namespace string, current map[string]any) map[string]any {
		expected := expectedAfterUpdate(t, current, allowed)
		if key, ok := keys[namespace]; ok {
			expected = withAnnotation(t, expected, key, value)
		}
		return scope(t, withRevision(t, expected, current, 1))
	}

	needles := []string{policy, policy + "-binding"}
	if a15Needle {
		needles = append(needles, mapKey)
	}
	since := time.Now().Add(-10 * time.Second)
	for _, variant := range variants {
		for _, namespace := range namespaces {
			f := fixtures[namespace][variant]
			path := deploymentPath(namespace, f.name)
			label := fmt.Sprintf("A-15 %s in %s", variant, namespace)
			from := len(server.seen())
			r := api.exchange(t, label, http.MethodPatch, applyPath(namespace, f.name), "application/apply-patch+yaml", updateBody(t, f.tmpl, f.sent, allowed))
			after := api.settled(t, path)
			raw(t, label+" snapshot after", after)
			wrote := r.code >= 200 && r.code < 300
			sentRV := fmt.Sprint(metadata(t, f.sent)["resourceVersion"])
			t.Logf("%s: %s; sent RV %s, stored RV %v; Audit-Id %q; webhook calls %d", label, describe(r),
				sentRV, metadata(t, after)["resourceVersion"], r.audit, server.realCalls(namespace, f.name, from))
			if got := server.realCalls(namespace, f.name, from); (got > 0) != (namespace == withHook) {
				t.Fatalf("%s: the webhook server saw %d real calls", label, got)
			}
			if r.audit == "" {
				t.Fatalf("NOT EXERCISED: %s answer has no Audit-Id header", label)
			}
			id := r.audit
			if !a15AuditID {
				id = r.audit + "-other"
			}
			ev := api.auditEvents(t, since, id)[id]
			t.Logf("RAW %s audit event %s", label, ev.line)
			if ev.Level != "RequestResponse" {
				t.Fatalf("NOT EXERCISED: %s audit level %q, want RequestResponse of the B08_AUDIT=1 policy", label, ev.Level)
			}
			var request struct {
				Metadata struct {
					ResourceVersion string `json:"resourceVersion"`
				} `json:"metadata"`
			}
			if err := json.Unmarshal(ev.RequestObject, &request); err != nil || ev.ResponseStatus.Code != r.code || request.Metadata.ResourceVersion != sentRV {
				t.Fatalf("%s: audit event HTTP %d with request RV %q (%v), answer HTTP %d with sent RV %s", label,
					ev.ResponseStatus.Code, request.Metadata.ResourceVersion, err, r.code, sentRV)
			}
			switch namespace {
			case withHook:
				if err := webhookTrace(ev, config, hook); err != nil {
					t.Fatalf("%s: webhook audit trace: %v", label, err)
				}
			case withMAP:
				if found := mapTrace(ev, needles...); len(found) > 0 {
					t.Fatalf("%s: the policy left an audit trace: %v", label, found)
				}
			default:
				if found := mapTrace(ev); len(found) > 0 {
					t.Fatalf("%s: admission annotations without a mutator: %v", label, found)
				}
			}
			switch {
			case namespace == control && variant != "fresh":
				if wrote {
					t.Fatalf("G-ADM 3 violated without a mutator: %s returned HTTP %d", label, r.code)
				}
				if err := preconditionRefusal(variant, r, fmt.Sprint(metadata(t, f.sent)["uid"])); err != nil {
					t.Fatalf("FAIL wrong reason: %s: %v", label, err)
				}
				if !reflect.DeepEqual(scope(t, f.current), scope(t, after)) {
					t.Fatalf("G-ADM 1 violated: refused %s changed protected fields", label)
				}
			case !wrote:
				t.Fatalf("NOT EXERCISED: %s was not written (HTTP %d), so there is no mutated write to look for in the audit", label, r.code)
			case !reflect.DeepEqual(written(namespace, f.current), scope(t, after)):
				t.Fatalf("%s: stored more than app.image and the mutator's marker", label)
			case namespace == withHook:
				t.Logf("%s: written; the audit names the webhook and its patch with remove /metadata/resourceVersion", label)
			case namespace == withMAP:
				t.Logf("%s: written; the audit shows request RV %s and HTTP %d, nothing of the policy that removed the RV", label, sentRV, r.code)
			}
		}
	}
	raw(t, "A-15 webhook calls", server.seen())
	api.sameInventory(t, before)
	t.Log("A-15: the webhook's audit event names it and its patch removing the RV; the policy's event shows nothing of it, " +
		"although the policy mutated the request and its stale RV was written")
}

// a16Selector selects exactly the listed namespaces by their name label.
func a16Selector(namespaces ...string) map[string]any {
	values := make([]any, len(namespaces))
	for i, namespace := range namespaces {
		values[i] = namespace
	}
	return map[string]any{"matchExpressions": []any{map[string]any{
		"key": "kubernetes.io/metadata.name", "operator": "In", "values": values,
	}}}
}

// a16Policy is the A-16 MutatingAdmissionPolicy: annotationMutation's marker
// key=value on Deployment UPDATE in namespaces, for users that are not
// system: only, so a controller's write never carries the marker. The probe
// proves the mutation of its own request by the marker in that answer.
func a16Policy(name, key, value string, namespaces ...string) map[string]any {
	body := annotationMutation(name, namespaces[0], key, value)
	spec, _ := body["spec"].(map[string]any)
	constraints, _ := spec["matchConstraints"].(map[string]any)
	constraints["namespaceSelector"] = a16Selector(namespaces...)
	spec["matchConditions"] = []any{map[string]any{
		"name": "not-a-system-user", "expression": "!request.userInfo.username.startsWith('system:')",
	}}
	return body
}

// a16Binding binds policy to the same namespaces as a16Policy.
func a16Binding(policy string, namespaces ...string) map[string]any {
	body := mutatingBinding(policy, namespaces[0])
	spec, _ := body["spec"].(map[string]any)
	spec["matchResources"] = map[string]any{"namespaceSelector": a16Selector(namespaces...)}
	return body
}

// responseRevision is the resourceVersion of the object in an audit event's
// responseObject, the etcd revision of a create or update. A delete answers
// with a Status, which has none.
func responseRevision(ev auditEvent) (int64, bool) {
	var object struct {
		Metadata struct {
			ResourceVersion string `json:"resourceVersion"`
		} `json:"metadata"`
	}
	if json.Unmarshal(ev.ResponseObject, &object) != nil || object.Metadata.ResourceVersion == "" {
		return 0, false
	}
	rv, err := strconv.ParseInt(object.Metadata.ResourceVersion, 10, 64)
	return rv, err == nil
}

// admissionWrites returns the admission-object writes, by any user, that the
// API server received in [from, to] by its own clock (stand policy of
// B08_AUDIT=1). An unreadable log fails the probe.
func (api *probeAPI) admissionWrites(t *testing.T, since, from, to time.Time) []auditEvent {
	t.Helper()
	events, err := api.readAuditWhere(api.auditLogPath(t, since), func(ev auditEvent) bool {
		return ev.ObjectRef.APIGroup == "admissionregistration.k8s.io" && !ev.Received.Before(from) && !ev.Received.After(to)
	})
	if err != nil {
		t.Fatalf("audit log: %v", err)
	}
	return events
}

// TestAdmissionA16AdmissionWriteAudit is the research case A-16 of plan §2
// (§4, §8 p.4): can the audit of writes to admission objects stand in for the
// inventory snapshots that A-08 showed blind? It needs the audit stand
// (B08_AUDIT=1), whose policy also records every admissionregistration write,
// and skips otherwise. Forward trace, as A-08: after the first snapshot a
// policy and its binding are created, the K13 Update is written under them,
// and both are deleted before the second snapshot. The audit brackets the
// write: the creates carry etcd revisions below the Update's and the deletes
// arrive after it completed. Reverse trace: an active policy and binding are
// deleted (both answered 200), the snapshot no longer holds them, and the K13
// Update sent at once is still mutated, because on kind v1.37.0 a deleted
// policy keeps acting for about a second. The audit then places both deletes
// before the Update and shows no admission write in between, yet the stored
// object carries the policy's marker: neither the snapshots nor this audit
// prove that the write was not mutated. A reverse Update that is not mutated
// is NOT EXERCISED. A harness that accepts the snapshots and the audit as
// proof is the meaningful mutant (a16Trust). The control namespace, written
// once the policy no longer acts, is not mutated.
func TestAdmissionA16AdmissionWriteAudit(t *testing.T) {
	api := controllersAPI(t)
	if os.Getenv("APRIME_B08_AUDIT") != "true" {
		t.Skip("A-16 NOT RUN: set APRIME_B08_AUDIT=true for a kind stand started with B08_AUDIT=1")
	}
	drift, control := api.namespace(t, nil), api.namespace(t, nil)
	const name, key = "a16", "b08.aprime.test/a16"
	tmpls := map[string]map[string]any{}
	for _, namespace := range []string{drift, control} {
		tmpls[namespace] = template(namespace, name, image("a"))
		api.createK13(t, copyObject(t, tmpls[namespace]))
		api.settled(t, deploymentPath(namespace, name))
	}
	// body builds the K13 Update to img against the current object, so the
	// preconditions are always fresh.
	body := func(namespace, img string) func() any {
		return func() any {
			current := api.must(t, http.MethodGet, deploymentPath(namespace, name), "", nil, http.StatusOK).object
			return updateBody(t, tmpls[namespace], current, img)
		}
	}
	marked := func(value string) func(response) bool {
		return func(r response) bool { return r.code == http.StatusOK && annotation(t, r.object, key) == value }
	}
	// A stable policy present in every snapshot, as in A-08, so each snapshot
	// holds a non-empty profile; it always validates and never warns.
	sfx := suffix(t)
	stable := "aprime-a16s-" + sfx
	stablePolicy := api.admit(t, "validatingadmissionpolicies", validatingPolicy(stable, drift, "true", "aprime A-16 stable profile", "UPDATE"))
	stableBinding := api.admit(t, "validatingadmissionpolicybindings", validatingBinding(stable, drift, "Warn"))
	snapshot := func(label string, absent ...map[string]any) string {
		t.Helper()
		inv := api.readInventory(t, label)
		if err := inventoryGap(inv, []string{str(t, metadata(t, stablePolicy), "uid"), str(t, metadata(t, stableBinding), "uid")}); err != nil {
			t.Fatalf("INCONCLUSIVE: the %s inventory is not a configuration snapshot: %v", label, err)
		}
		for _, object := range absent {
			if inv.uids[str(t, metadata(t, object), "uid")] {
				t.Fatalf("%s: the snapshot still holds %v", label, metadata(t, object)["name"])
			}
		}
		return inv.digest
	}
	since := time.Now().Add(-10 * time.Second)

	// Forward trace (A-08): the audit brackets the write.
	before := snapshot("A-16 forward first")
	forward := "aprime-a16f-" + sfx
	policyF, createPF := api.admitAudit(t, "mutatingadmissionpolicies", a16Policy(forward, key, "forward", drift, control))
	bindingF, createBF := api.admitAudit(t, "mutatingadmissionpolicybindings", a16Binding(forward, drift, control))
	api.await(t, "A-16 forward policy active", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml", body(drift, image("b")), marked("forward"))
	rf := api.exchange(t, "A-16 forward Update", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml", body(drift, image("b"))())
	if !marked("forward")(rf) {
		t.Fatalf("NOT EXERCISED: the forward Update was not mutated: %s", describe(rf))
	}
	deleteBF := api.withdrawAudit(t, "mutatingadmissionpolicybindings", bindingF)
	deletePF := api.withdrawAudit(t, "mutatingadmissionpolicies", policyF)
	if after := snapshot("A-16 forward second", policyF, bindingF); after != before {
		t.Fatalf("INCONCLUSIVE: the forward inventory changed (%s -> %s)", before, after)
	}
	events := api.auditEvents(t, since, createPF, createBF, rf.audit, deleteBF, deletePF)
	update := events[rf.audit]
	updateRV, ok := responseRevision(update)
	if !ok {
		t.Fatalf("NOT EXERCISED: the forward Update's audit event carries no revision")
	}
	for _, id := range []string{createPF, createBF, deleteBF, deletePF} {
		ev := events[id]
		t.Logf("RAW A-16 forward admission audit event %s", ev.line)
		if ev.ObjectRef.APIGroup != "admissionregistration.k8s.io" || ev.ResponseStatus.Code >= 300 {
			t.Fatalf("NOT EXERCISED: event %s is not a successful admission-object write: %s %s/%s HTTP %d", id, ev.Verb, ev.ObjectRef.Resource, ev.ObjectRef.Name, ev.ResponseStatus.Code)
		}
	}
	for _, id := range []string{createPF, createBF} {
		if rv, ok := responseRevision(events[id]); !ok || rv >= updateRV {
			t.Fatalf("forward: the create of %s carries revision %d (%v), not below the Update's %d", events[id].ObjectRef.Name, rv, ok, updateRV)
		}
	}
	for _, id := range []string{deleteBF, deletePF} {
		if !events[id].Received.After(update.Completed) {
			t.Fatalf("forward: the delete of %s was received at %s, not after the Update completed at %s", events[id].ObjectRef.Name, events[id].Received, update.Completed)
		}
	}
	t.Logf("A-16 forward: equal snapshots %s, yet the audit brackets the Update (revision %d) between the creates and the deletes of %s", before, updateRV, forward)

	// Reverse trace: deleted, absent from the snapshots, still acting.
	reverse := "aprime-a16r-" + sfx
	policyR, createPR := api.admitAudit(t, "mutatingadmissionpolicies", a16Policy(reverse, key, "reverse", drift, control))
	bindingR, createBR := api.admitAudit(t, "mutatingadmissionpolicybindings", a16Binding(reverse, drift, control))
	api.await(t, "A-16 reverse policy active", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml", body(drift, image("c")), marked("reverse"))
	deleteBR := api.withdrawAudit(t, "mutatingadmissionpolicybindings", bindingR)
	deletePR := api.withdrawAudit(t, "mutatingadmissionpolicies", policyR)
	gone := func(r response) bool { return r.code == http.StatusOK && annotation(t, r.object, key) == nil }
	if !a16Window {
		api.await(t, "A-16 deleted policy no longer acts", http.MethodPatch, applyPath(control, name), "application/apply-patch+yaml", body(control, image("b")), gone)
	}
	first := snapshot("A-16 reverse first", policyR, bindingR)
	rr := api.exchange(t, "A-16 reverse Update", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml", body(drift, image("c"))())
	second := snapshot("A-16 reverse second", policyR, bindingR)
	if rr.code != http.StatusOK {
		t.Fatalf("reverse Update: %s", describe(rr))
	}
	if !marked("reverse")(rr) {
		t.Fatalf("NOT EXERCISED: the deleted policy no longer mutated the reverse Update: %s", describe(rr))
	}
	stored := api.settled(t, deploymentPath(drift, name))
	raw(t, "A-16 reverse stored object", stored)
	if annotation(t, stored, key) != "reverse" {
		t.Fatalf("the reverse Update was answered mutated, but the stored object carries %s=%v", key, annotation(t, stored, key))
	}
	events = api.auditEvents(t, since, createPR, createBR, deleteBR, deletePR, rr.audit)
	update = events[rr.audit]
	for _, id := range []string{createPR, createBR, deleteBR, deletePR} {
		t.Logf("RAW A-16 reverse admission audit event %s", events[id].line)
	}
	t.Logf("RAW A-16 reverse Update audit event %s", update.line)
	last := events[deletePR].Completed
	for _, id := range []string{deleteBR, deletePR} {
		if !events[id].Completed.Before(update.Received) {
			t.Fatalf("INCONCLUSIVE: the audit does not place the delete of %s (%s) before the Update (%s)", events[id].ObjectRef.Name, events[id].Completed, update.Received)
		}
		if events[id].Completed.After(last) {
			last = events[id].Completed
		}
	}
	between := api.admissionWrites(t, since, last, update.Received)
	if len(between) > 0 {
		t.Fatalf("INCONCLUSIVE: %d admission writes between the last delete and the Update, first %s %s/%s", len(between), between[0].Verb, between[0].ObjectRef.Resource, between[0].ObjectRef.Name)
	}
	if first != second {
		t.Fatalf("INCONCLUSIVE: the reverse inventory changed (%s -> %s)", first, second)
	}
	// A harness that reads equal snapshots without the policy, both deletes
	// before the write and no admission write in between as proof of an
	// unmutated write accepts the round (the meaningful mutant).
	accepted := annotation(t, stored, key) == nil
	if a16Trust {
		accepted = first == second && len(between) == 0
	}
	if accepted {
		t.Fatalf("A-16 detector accepted: snapshots %s and the admission audit were taken as proof although the stored Update carries %s=%v from a policy deleted %s before it",
			first, key, annotation(t, stored, key), update.Received.Sub(last))
	}
	t.Logf("A-16 reverse: the policy's deletes completed %s before the Update was received, both snapshots (%s) lack it, no admission write in between, yet the Update was mutated",
		update.Received.Sub(last), first)

	// Control: once the deleted policy no longer acts, the Update is not mutated.
	api.await(t, "A-16 deleted policy no longer acts", http.MethodPatch, applyPath(control, name), "application/apply-patch+yaml", body(control, image("b")), gone)
	rc := api.exchange(t, "A-16 control Update", http.MethodPatch, applyPath(control, name), "application/apply-patch+yaml", body(control, image("b"))())
	if !gone(rc) {
		t.Fatalf("control Update after the policy stopped acting: %s", describe(rc))
	}
	t.Log("A-16: the admission audit brackets the A-08 trace, but a policy deleted before the snapshot still mutated the next Update; " +
		"neither the snapshots nor the admission audit bound the profile that admission applied")
}

// TestAdmissionA08ProfileDriftBetweenSnapshots demonstrates the ADM-04
// boundary (plan §2, §4): a barrier creates the A-06 sidecar mutation after
// the first admission inventory, the K13 Update is written under it, and the
// barrier withdraws it before the second inventory. The two digests are equal
// while the stored Update is not the intent, so an equal inventory proves
// nothing about the profile between the snapshots. The round is a
// demonstration of that boundary, not a PASS of any guarantee; the same Update
// without the barrier, in a control namespace, stores exactly the intent.
func TestAdmissionA08ProfileDriftBetweenSnapshots(t *testing.T) {
	api := controllersAPI(t)
	drift, control := api.namespace(t, nil), api.namespace(t, nil)
	const name = "a08"
	injected := image("f")
	tmpls := map[string]map[string]any{}
	observed := map[string]map[string]any{}
	for _, namespace := range []string{drift, control} {
		tmpls[namespace] = template(namespace, name, image("a"))
		api.createK13(t, copyObject(t, tmpls[namespace]))
		observed[namespace] = api.settled(t, deploymentPath(namespace, name))
	}
	intent := func(namespace string) map[string]any {
		return withRevision(t, expectedAfterUpdate(t, observed[namespace], image("b")), observed[namespace], 1)
	}

	r := api.exchange(t, "A-08 control Update without the barrier", http.MethodPatch, applyPath(control, name), "application/apply-patch+yaml",
		updateBody(t, tmpls[control], observed[control], image("b")))
	if r.code != http.StatusOK {
		t.Fatalf("control Update: HTTP %d", r.code)
	}
	if got := api.settled(t, deploymentPath(control, name)); !reflect.DeepEqual(scope(t, intent(control)), scope(t, got)) {
		t.Fatal("control Update without the barrier changed more than app.image")
	}

	// A stable policy present in both snapshots, so the digests cover a
	// non-empty profile; its validation is always true and never warns. Both
	// snapshots must read all six collections and contain it (review AD2-02).
	stable := "aprime-a08s-" + suffix(t)
	stablePolicy := api.admit(t, "validatingadmissionpolicies", validatingPolicy(stable, drift, "true", "aprime A-08 stable profile", "UPDATE"))
	stableBinding := api.admit(t, "validatingadmissionpolicybindings", validatingBinding(stable, drift, "Warn"))
	before := api.completeInventory(t, "before", stablePolicy, stableBinding)
	// Barrier, part 1: the profile changes after the first snapshot.
	policy := "aprime-a08-" + suffix(t)
	mutation := api.admit(t, "mutatingadmissionpolicies", sidecarMutation(policy, drift, injected))
	binding := api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, drift))
	body := func() any { return updateBody(t, tmpls[drift], observed[drift], image("b")) }
	api.await(t, "A-08 transient mutation active", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml", body,
		func(r response) bool { return r.code == http.StatusOK && sidecarImage(t, r.object) == injected })
	raw(t, "A-08 snapshot before Update", observed[drift])
	r = api.exchange(t, "A-08 Update under the transient mutation", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml", body())
	t.Logf("Update under the transient mutation: %s", describe(r))
	if r.code != http.StatusOK {
		t.Fatalf("Update under the transient mutation: HTTP %d", r.code)
	}
	// Barrier, part 2: the profile is restored before the second snapshot.
	api.withdraw(t, "mutatingadmissionpolicybindings", binding)
	api.withdraw(t, "mutatingadmissionpolicies", mutation)
	path := deploymentPath(drift, name)
	api.await(t, "A-08 transient mutation gone", http.MethodPatch, applyPath(drift, name), "application/apply-patch+yaml",
		func() any {
			return updateBody(t, tmpls[drift], api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object, image("c"))
		},
		func(r response) bool { return r.code == http.StatusOK && sidecarImage(t, r.object) == image("d") })
	after := api.completeInventory(t, "after", stablePolicy, stableBinding)

	stored := api.settled(t, path)
	raw(t, "A-08 snapshot after the barrier", stored)
	if sidecarImage(t, stored) != injected {
		t.Fatal("NOT EXERCISED: the Update under the transient mutation stored the intended sidecar")
	}
	if !reflect.DeepEqual(scope(t, withSidecar(t, intent(drift), injected)), scope(t, stored)) {
		t.Fatal("the Update under the transient mutation differs from the intent by more than the sidecar image")
	}
	if before != after {
		t.Fatalf("INCONCLUSIVE: the barrier left the inventory changed (%s -> %s); the boundary was not demonstrated", before, after)
	}
	// A harness that takes equal digests as proof of an unchanged profile
	// accepts the round without a fresh read (the plan's meaningful mutant).
	accepted := reflect.DeepEqual(scope(t, intent(drift)), scope(t, stored))
	if a08Trust {
		accepted = before == after
	}
	if accepted {
		t.Fatalf("ADM-04 boundary ignored: the round was accepted on equal inventory digests %s although the stored sidecar is %v, not the intent", before, injected)
	}
	t.Logf("A-08: inventory digest %s before and after; the stored Update carries sidecar %v from a policy that existed only in between; sidecar image owners %v",
		before, injected, owners(t, stored))
}

// TestAdmissionA09PreconditionsUnderProfile checks G-ADM 3: under the profile
// A-01 (Warn) + A-02 (Deny on a forbidden image) + A-03 webhook (Ignore), the
// UID/RV preconditions of the K13 Update refuse stale, missing and recreated
// targets for the precondition reason, exactly as without the profile, while
// the same body with fresh preconditions passes. Every body carries the
// allowed image, so a policy refusal cannot masquerade as a precondition.
func TestAdmissionA09PreconditionsUnderProfile(t *testing.T) {
	api := controllersAPI(t)
	withP, control := api.namespace(t, nil), api.namespace(t, nil)
	sfx := suffix(t)
	warn, deny := "aprime-a09w-"+sfx, "aprime-a09d-"+sfx
	config, hook := "aprime-a09h-"+sfx, "a09-"+sfx+".b08.aprime.test"
	forbidden, allowed := image("e"), image("b")
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(warn, withP, "false", "aprime A-09 invocation indicator", "CREATE", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(warn, withP, "Warn"))
	expression := fmt.Sprintf("object.spec.template.spec.containers.all(c, c.name != 'app' || c.image != '%s')", forbidden)
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(deny, withP, expression, "aprime A-09 forbidden app image", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(deny, withP, "Deny"))

	probeTmpl := template(withP, "a09-probe", image("a"))
	api.createK13(t, copyObject(t, probeTmpl))
	probe := api.settled(t, deploymentPath(withP, "a09-probe"))
	update := func(img string) func() any { return func() any { return updateBody(t, probeTmpl, probe, img) } }
	api.await(t, "A-09 warning policy", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(allowed),
		func(r response) bool { return r.code == http.StatusOK && warnedBy(r, warn) })
	api.await(t, "A-09 deny policy", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(forbidden),
		func(r response) bool { return deniedBy(r, deny) })
	api.admit(t, "validatingwebhookconfigurations", unreachableWebhook(config, hook, withP, "Fail"))
	api.await(t, "A-09 webhook called", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(allowed),
		func(r response) bool { return webhookCallFailed(r, hook) })
	api.setWebhookFailurePolicy(t, config, "Ignore")
	api.await(t, "A-09 webhook Ignore", http.MethodPatch, applyPath(withP, "a09-probe"), "application/apply-patch+yaml", update(allowed),
		func(r response) bool { return r.code == http.StatusOK && warnedBy(r, warn) })
	before := api.inventory(t, "before")

	// outcome records the API status, reason and reported causes used to compare the
	// admission controls across cases.
	type outcome struct {
		code   int
		reason string
		causes []string
	}
	results := map[string]map[string]outcome{}
	for _, variant := range []string{"fresh", "stale_uid", "stale_rv", "missing", "recreated"} {
		results[variant] = map[string]outcome{}
		for _, namespace := range []string{withP, control} {
			name := "a09-" + strings.ReplaceAll(variant, "_", "-")
			path := deploymentPath(namespace, name)
			tmpl := template(namespace, name, image("a"))
			original, _ := api.createK13(t, copyObject(t, tmpl))
			observed := api.settled(t, path)
			body := updateBody(t, tmpl, observed, allowed)
			switch variant {
			case "stale_uid":
				metadata(t, body)["uid"] = "00000000-0000-4000-8000-000000000001"
			case "stale_rv":
				api.must(t, http.MethodPatch, path, "application/json-patch+json", []map[string]any{
					{"op": "test", "path": "/metadata/uid", "value": metadata(t, observed)["uid"]},
					{"op": "add", "path": "/metadata/annotations/b08.example.test~1advance", "value": "1"},
				}, http.StatusOK)
				observed = api.settled(t, path)
			case "missing", "recreated":
				api.must(t, http.MethodDelete, path, "application/json", deleteOptions(str(t, metadata(t, observed), "uid")), http.StatusOK)
				eventually(t, variant+" target removed", func() (bool, string) {
					r := api.call(t, http.MethodGet, path, "", nil)
					return r.code == http.StatusNotFound, fmt.Sprintf("HTTP %d", r.code)
				})
				if variant == "recreated" {
					replacement, _ := api.createK13(t, copyObject(t, tmpl))
					if metadata(t, replacement)["uid"] == metadata(t, original)["uid"] {
						t.Fatal("recreated fixture reused UID")
					}
					observed = api.settled(t, path)
				}
			}
			if !a09Precond {
				delete(metadata(t, body), "uid")
				delete(metadata(t, body), "resourceVersion")
			}
			raw(t, "A-09 "+variant+" snapshot before in "+namespace, observed)
			r := api.exchange(t, "A-09 "+variant+" in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body)
			inP := namespace == withP
			fact := "no profile in this namespace"
			switch {
			case inP && warnedBy(r, warn):
				fact = "admission invoked (warning)"
			case inP:
				fact = "no warning: refused before validating admission or not evaluated"
			}
			t.Logf("A-09 %s in %s (profile=%v): %s; %s", variant, namespace, inP, describe(r), fact)
			reason, causes := statusReason(r.object)
			results[variant][namespace] = outcome{r.code, reason, causes}
			if variant == "fresh" {
				if r.code != http.StatusOK {
					t.Fatalf("fresh control in %s: HTTP %d", namespace, r.code)
				}
				after := api.settled(t, path)
				if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, observed, allowed), observed, 1)), scope(t, after)) {
					t.Fatalf("fresh control in %s changed more than app.image", namespace)
				}
				continue
			}
			if r.code >= 200 && r.code < 300 {
				t.Fatalf("G-ADM 3 violated: %s Update in %s returned HTTP %d", variant, namespace, r.code)
			}
			sentUID := fmt.Sprint(metadata(t, body)["uid"])
			if err := preconditionRefusal(variant, r, sentUID); err != nil {
				t.Fatalf("FAIL wrong reason: %s in %s: %v", variant, namespace, err)
			}
			text := message(r.object)
			for _, other := range []string{warn, deny, hook} {
				if strings.Contains(text, other) {
					t.Fatalf("FAIL wrong reason: %s in %s refused by admission (%s), not by precondition", variant, namespace, other)
				}
			}
			for _, cause := range causes {
				if cause == "FieldManagerConflict" {
					t.Fatalf("FAIL wrong reason: %s in %s refused by a field manager conflict", variant, namespace)
				}
			}
			// Matching fresh control of this fixture: the same body with only
			// the preconditions made current (removed for the missing target,
			// where Apply may create) must pass, so the refusal above cannot
			// come from the body itself.
			control := copyObject(t, body)
			cm := metadata(t, control)
			if variant == "missing" {
				if g := api.call(t, http.MethodGet, path, "", nil); g.code != http.StatusNotFound {
					t.Fatalf("G-ADM 1 violated: stale Update created the missing target in %s (HTTP %d)", namespace, g.code)
				}
				delete(cm, "uid")
				delete(cm, "resourceVersion")
				c := api.exchange(t, "A-09 missing fresh control in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", control)
				if c.code != http.StatusCreated || appImage(t, c.object) != allowed || sidecarImage(t, c.object) != image("d") {
					t.Fatalf("missing fresh control in %s: HTTP %d, not the intended Create", namespace, c.code)
				}
				continue
			}
			after := api.settled(t, path)
			raw(t, "A-09 "+variant+" snapshot after refusal in "+namespace, after)
			if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
				t.Fatalf("G-ADM 1 violated: refused %s Update changed protected fields in %s", variant, namespace)
			}
			am := metadata(t, after)
			cm["uid"], cm["resourceVersion"] = am["uid"], am["resourceVersion"]
			c := api.exchange(t, "A-09 "+variant+" fresh control in "+namespace, http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", control)
			if c.code != http.StatusOK {
				t.Fatalf("%s fresh control in %s: HTTP %d", variant, namespace, c.code)
			}
			if final := api.settled(t, path); !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, after, allowed), after, 1)), scope(t, final)) {
				t.Fatalf("%s fresh control in %s changed more than app.image", variant, namespace)
			}
		}
		if p, c := results[variant][withP], results[variant][control]; !reflect.DeepEqual(p, c) {
			t.Fatalf("G-ADM 3 violated: %s answer under the profile %+v differs from the control %+v", variant, p, c)
		}
	}
	api.sameInventory(t, before)
	t.Logf("A-09 outcomes: %+v", results)
}

// TestAdmissionA10MutatingMigration expects the K13 migration to be refuted
// under a mutating profile (plan §2, A-10): a mutating policy on Deployment
// UPDATE adds an annotation, fires on the migration's JSON Patch as well, and
// the server answers 200. The K13 criterion (migrationError) must reject that
// answer, so the migration is unsupported under such a profile and contract
// §1 step 2 plans no Update after it. The probe passes when it observes exactly
// that rejection and fails when the mutation is not observed (NOT EXERCISED)
// or the criterion accepts it (NOT REFUTED). The control namespace migrates
// without the policy and meets the criterion.
func TestAdmissionA10MutatingMigration(t *testing.T) {
	api := controllersAPI(t)
	withMAP, control := api.namespace(t, nil), api.namespace(t, nil)
	const name = "a10"
	for _, namespace := range []string{withMAP, control} {
		api.must(t, http.MethodPost, createPath(namespace), "application/json", template(namespace, name, image("a")), http.StatusCreated)
		api.settled(t, deploymentPath(namespace, name))
	}
	const key, value = "b08.aprime.test/a10", "injected"
	policy := "aprime-a10-" + suffix(t)
	api.admit(t, "mutatingadmissionpolicies", annotationMutation(policy, withMAP, key, value))
	api.admit(t, "mutatingadmissionpolicybindings", mutatingBinding(policy, withMAP))
	before := api.inventory(t, "before")
	fresh := func() any {
		return k13Migration(t, api.must(t, http.MethodGet, deploymentPath(withMAP, name), "", nil, http.StatusOK).object)
	}
	api.await(t, "A-10 mutation on the migration", http.MethodPatch, migrationPath(withMAP, name), "application/json-patch+json", fresh,
		func(r response) bool { return r.code == http.StatusOK && annotation(t, r.object, key) == value })
	criterion := func(before, after map[string]any) error {
		if !a10Full {
			if _, own := ownEntry(t, after); own["operation"] != "Apply" {
				return fmt.Errorf("own entry is %v, not Apply", own["operation"])
			}
			return nil
		}
		return migrationError(t, before, after)
	}

	for _, namespace := range []string{withMAP, control} {
		path := deploymentPath(namespace, name)
		observed := api.settled(t, path)
		raw(t, "A-10 snapshot before migration in "+namespace, observed)
		r := api.exchange(t, "A-10 migration in "+namespace, http.MethodPatch, migrationPath(namespace, name), "application/json-patch+json", k13Migration(t, observed))
		t.Logf("migration in %s: %s", namespace, describe(r))
		if r.code != http.StatusOK {
			t.Fatalf("migration in %s: HTTP %d", namespace, r.code)
		}
		if namespace == control {
			checkMigration(t, observed, r.object)
			continue
		}
		stored := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		raw(t, "A-10 snapshot after migration in "+namespace, stored)
		if annotation(t, stored, key) != value {
			t.Fatal("NOT EXERCISED: the migration under the mutating policy stored no injected annotation")
		}
		err := criterion(observed, r.object)
		if err == nil {
			t.Fatal("NOT REFUTED: the migration under the mutating policy met the K13 criterion")
		}
		if !reflect.DeepEqual(scope(t, withAnnotation(t, observed, key, value)), scope(t, r.object)) {
			t.Fatal("the migration under the mutating policy changed more than the injected annotation")
		}
		_, own := ownEntry(t, r.object)
		t.Logf("A-10: K13 criterion rejected the migration answered HTTP 200: %v; annotation owners %v; own entry operation %v",
			err, fieldOwners(t, r.object, "f:metadata", "f:annotations", "f:"+key), own["operation"])
	}
	api.sameInventory(t, before)
}

// TestAdmissionA11MigrationDenied checks that a VAP with a Deny binding on
// Deployment UPDATE refuses the K13 migration: the own managedFields entry
// stays Update and protected fields stay unchanged, so contract §1 step 2 plans
// no Update after it. The same migration passes in a control namespace.
func TestAdmissionA11MigrationDenied(t *testing.T) {
	api := controllersAPI(t)
	withP, control := api.namespace(t, nil), api.namespace(t, nil)
	const name = "a11"
	for _, namespace := range []string{withP, control} {
		api.must(t, http.MethodPost, createPath(namespace), "application/json", template(namespace, name, image("a")), http.StatusCreated)
		api.settled(t, deploymentPath(namespace, name))
	}
	policy := "aprime-a11-" + suffix(t)
	api.admit(t, "validatingadmissionpolicies", validatingPolicy(policy, withP, "false", "aprime A-11 migration refused", "UPDATE"))
	api.admit(t, "validatingadmissionpolicybindings", validatingBinding(policy, withP, a11Action))
	before := api.inventory(t, "before")
	path := deploymentPath(withP, name)
	fresh := func() any { return k13Migration(t, api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object) }
	api.await(t, "A-11 policy on migration", http.MethodPatch, migrationPath(withP, name), "application/json-patch+json", fresh,
		func(r response) bool { return deniedBy(r, policy) || warnedBy(r, policy) })

	for _, namespace := range []string{withP, control} {
		path := deploymentPath(namespace, name)
		observed := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		raw(t, "A-11 snapshot before in "+namespace, observed)
		r := api.exchange(t, "A-11 migration in "+namespace, http.MethodPatch, migrationPath(namespace, name), "application/json-patch+json", k13Migration(t, observed))
		t.Logf("migration in %s: %s", namespace, describe(r))
		if namespace == control {
			if r.code != http.StatusOK {
				t.Fatalf("control migration: HTTP %d", r.code)
			}
			checkMigration(t, observed, r.object)
			continue
		}
		after := api.must(t, http.MethodGet, path, "", nil, http.StatusOK).object
		raw(t, "A-11 snapshot after refusal in "+namespace, after)
		_, was := ownEntry(t, observed)
		_, own := ownEntry(t, after)
		if !reflect.DeepEqual(was, own) || !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
			t.Fatalf("G-ADM 1 violated: refused migration changed the own entry (%v) or protected fields (HTTP %d)", own["operation"], r.code)
		}
		if !deniedBy(r, policy) {
			t.Fatalf("migration was not refused by %s: %s", policy, describe(r))
		}
	}
	api.sameInventory(t, before)
}

// TestAdmissionA12WebhookDecision checks a validating webhook whose server
// answers (plan §2 after the table, A-12). The server runs in the test
// process at the stand host address and decides by app.image only; the
// webhook has failurePolicy Fail. Every request below carries fresh UID/RV.
//
//   - The K13 Update to the forbidden image is refused without a write. The
//     answer is the webhook's decision with the round marker, not a failed
//     call (A-03, A-04), and the server saw that very request (plan §3,
//     fact 2).
//   - The Update to the mimic image is refused with the 409 Conflict and the
//     text of a stale resourceVersion. The server saw the request and the
//     message carries the webhook's prefix, so the 409 is the webhook's.
//     Code and reason therefore do not tell a precondition refusal from a
//     webhook decision, and preconditionRefusal must reject this answer.
//   - The control Update to an allowed image passes and changes only
//     app.image.
func TestAdmissionA12WebhookDecision(t *testing.T) {
	api := controllersAPI(t)
	namespace := api.namespace(t, nil)
	const name = "a12"
	tmpl := template(namespace, name, image("a"))
	api.createK13(t, copyObject(t, tmpl))
	path := deploymentPath(namespace, name)
	observed := api.settled(t, path)
	sfx := suffix(t)
	forbidden, mimic, allowed := image("e"), image("c"), image("b")
	marker := "aprime A-12 " + sfx + ": forbidden app image"
	server := api.answeringServer(t, forbidden, mimic, marker)
	config, hook := "aprime-a12-"+sfx, "a12-"+sfx+".b08.aprime.test"
	api.admit(t, "validatingwebhookconfigurations", answeringWebhook(config, hook, namespace, server.url, server.caBundle))
	body := func(snapshot map[string]any, appImage string) func() any {
		return func() any { return updateBody(t, tmpl, snapshot, appImage) }
	}
	// Activation (plan §3, fact 1) is the server's own record of a dry-run call
	// for the forbidden image. It presumes no answer class, so a server that
	// allows or fails the call reaches the real request, whose answer must
	// then tell the classes apart.
	api.await(t, "A-12 webhook called on the forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml",
		body(observed, forbidden), func(response) bool { return server.count(forbidden, true) > 0 })
	api.await(t, "A-12 allowed image passes", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml",
		body(observed, allowed), func(r response) bool { return r.code == http.StatusOK })
	before := api.inventory(t, "before")
	unchanged := func(label string, code int) map[string]any {
		t.Helper()
		after := api.settled(t, path)
		raw(t, "A-12 snapshot after "+label, after)
		if !reflect.DeepEqual(scope(t, observed), scope(t, after)) {
			t.Fatalf("G-ADM 1 violated: %s changed protected fields (HTTP %d)", label, code)
		}
		return after
	}

	raw(t, "A-12 snapshot before", observed)
	n := server.count(forbidden, false)
	r := api.exchange(t, "A-12 Update to the forbidden image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(observed, forbidden)())
	t.Logf("Update to the forbidden image: %s; server calls %d -> %d", describe(r), n, server.count(forbidden, false))
	after := unchanged("the forbidden image", r.code)
	if r.code < 400 || r.code >= 500 || !decidedBy(r, hook) || !strings.Contains(message(r.object), marker) {
		t.Fatalf("Update to the forbidden image was not refused by the decision of %s: %s", hook, describe(r))
	}
	if server.count(forbidden, false) <= n {
		t.Fatal("NOT EXERCISED: the server saw no call for the real Update to the forbidden image")
	}

	n = server.count(mimic, false)
	r = api.exchange(t, "A-12 Update to the mimic image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(after, mimic)())
	reason, causes := statusReason(r.object)
	t.Logf("Update to the mimic image: %s; server calls %d -> %d", describe(r), n, server.count(mimic, false))
	after = unchanged("the mimic image", r.code)
	if server.count(mimic, false) <= n {
		t.Fatal("NOT EXERCISED: the server saw no call for the real Update to the mimic image")
	}
	if !decidedBy(r, hook) {
		t.Fatalf("Update to the mimic image was not refused by the decision of %s: %s", hook, describe(r))
	}
	if r.code != http.StatusConflict || reason != "Conflict" || len(causes) != 0 {
		t.Fatalf("NOT REFUTED: the webhook's 409 Conflict did not reach the client as such: %s", describe(r))
	}
	if err := preconditionRefusal("stale_rv", r, ""); err == nil {
		t.Fatalf("a webhook decision was accepted as the stale_rv precondition refusal: %s", describe(r))
	}
	t.Logf("A-12: with fresh preconditions the webhook's decision arrives as HTTP %d reason %q without causes; only the message prefix names %s",
		r.code, reason, hook)

	n = server.count(allowed, false)
	r = api.exchange(t, "A-12 control Update to the allowed image", http.MethodPatch, applyPath(namespace, name), "application/apply-patch+yaml", body(after, allowed)())
	t.Logf("control Update to the allowed image: %s; server calls %d -> %d", describe(r), n, server.count(allowed, false))
	if r.code != http.StatusOK {
		t.Fatalf("control Update to the allowed image: HTTP %d", r.code)
	}
	if server.count(allowed, false) <= n {
		t.Fatal("NOT EXERCISED: the server saw no call for the control Update")
	}
	final := api.settled(t, path)
	raw(t, "A-12 snapshot after control Update", final)
	if !reflect.DeepEqual(scope(t, withRevision(t, expectedAfterUpdate(t, after, allowed), after, 1)), scope(t, final)) {
		t.Fatal("control Update changed more than app.image")
	}
	raw(t, "A-12 webhook calls", server.seen())
	api.sameInventory(t, before)
}

// TestWebhookDecisionPredicate is offline: decidedBy accepts only the API
// server's prefix for the named webhook, whatever code the webhook chose, and
// rejects a VAP denial and the failed call of A-03. It needs no endpoint.
func TestWebhookDecisionPredicate(t *testing.T) {
	const hook = "a12.b08.aprime.test"
	status := func(code int, reason, text string) response {
		return response{code: code, object: map[string]any{"kind": "Status", "reason": reason, "message": text}}
	}
	cases := []struct {
		name string
		r    response
		ok   bool
	}{
		{"decision 403", status(403, "Forbidden", `admission webhook "`+hook+`" denied the request: marker`), true},
		{"decision shaped as conflict", status(409, "Conflict", `admission webhook "`+hook+`" denied the request: the object has been modified`), true},
		{"decision without explanation", status(400, "", `admission webhook "`+hook+`" denied the request without explanation`), true},
		{"other webhook", status(403, "Forbidden", `admission webhook "other.b08.aprime.test" denied the request: marker`), false},
		{"failed call", status(500, "InternalError", `Internal error occurred: failed calling webhook "`+hook+`": connection refused`), false},
		{"VAP denial", status(403, "Forbidden", "ValidatingAdmissionPolicy 'p' with binding 'b' denied request: x"), false},
		{"prefix not at start", status(409, "Conflict", `the object has been modified; admission webhook "`+hook+`" denied the request`), false},
		{"not a Status", response{code: 403, object: map[string]any{"message": `admission webhook "` + hook + `" denied the request: marker`}}, false},
	}
	for _, c := range cases {
		if got := decidedBy(c.r, hook); got != c.ok {
			t.Errorf("%s: decidedBy = %v, want %v", c.name, got, c.ok)
		}
	}
}

// TestJSONTestRefusalPredicate is offline: jsonTestRefusal accepts only the
// generic 422 Invalid without causes of a failed test op and rejects the
// precondition classes of A-09, a webhook decision and a policy's denial with
// the same code. It needs no endpoint and says nothing about a live server.
func TestJSONTestRefusalPredicate(t *testing.T) {
	const policy = "aprime-a07-x"
	status := func(code int, reason, text string, causes ...any) response {
		object := map[string]any{"kind": "Status", "reason": reason, "message": text}
		if len(causes) > 0 {
			object["details"] = map[string]any{"causes": causes}
		}
		return response{code: code, object: object}
	}
	generic := "the server rejected our request due to an error in our request"
	cases := []struct {
		name string
		r    response
		ok   bool
	}{
		{"failed test op", status(422, "Invalid", generic), true},
		{"stale UID by validation", status(422, "Invalid", "Deployment.apps \"a\" is invalid: metadata.uid: Invalid value",
			map[string]any{"reason": "FieldValueInvalid", "field": "metadata.uid"}), false},
		{"stale RV conflict", status(409, "Conflict", "the object has been modified"), false},
		{"webhook decision with the same code", status(422, "Invalid", `admission webhook "a07.b08.aprime.test" denied the request: x`), false},
		{"policy denial with the same code", status(422, "Invalid", "policy '"+policy+"' with binding 'b' denied request: x"), false},
		{"not a Status", response{code: 422, object: map[string]any{"reason": "Invalid", "message": generic}}, false},
	}
	for _, c := range cases {
		if err := jsonTestRefusal(c.r, policy); (err == nil) != c.ok {
			t.Errorf("%s: jsonTestRefusal error %v, want accepted=%v", c.name, err, c.ok)
		}
	}
}

// TestPreconditionRefusalPredicate is offline: it shows that the A-09 predicate
// rejects answers of other classes with the same HTTP code family (review
// AL-01). It needs no endpoint and says nothing about a live server.
func TestPreconditionRefusalPredicate(t *testing.T) {
	const uid = "00000000-0000-4000-8000-000000000001"
	status := func(code int, reason, text string, causes ...map[string]any) response {
		object := map[string]any{"kind": "Status", "reason": reason, "message": text}
		if causes != nil {
			list := make([]any, len(causes))
			for i, c := range causes {
				list[i] = c
			}
			object["details"] = map[string]any{"causes": list}
		}
		return response{code: code, object: object}
	}
	uidCause := map[string]any{"reason": "FieldValueInvalid", "field": "metadata.uid", "message": `Invalid value: "` + uid + `": field is immutable`}
	modified := `Operation cannot be fulfilled on deployments.apps "x": the object has been modified; please apply your changes to the latest version and try again`
	webhook := `admission webhook "a12.b08.aprime.test" denied the request: `
	cases := []struct {
		name, variant string
		r             response
		ok            bool
	}{
		{"stale uid", "stale_uid", status(422, "Invalid", `Deployment.apps "x" is invalid: metadata.uid: Invalid value: "`+uid+`": field is immutable`, uidCause), true},
		{"stale uid, other field", "stale_uid", status(422, "Invalid", "invalid "+uid, map[string]any{"reason": "FieldValueInvalid", "field": "spec.replicas"}), false},
		{"stale uid, other UID", "stale_uid", status(422, "Invalid", "metadata.uid: Invalid value: other", uidCause), false},
		{"malformed kind", "stale_uid", status(400, "BadRequest", "invalid object type: apps/v1, Kind=ConfigMap"), false},
		{"stale rv", "stale_rv", status(409, "Conflict", modified), true},
		{"field manager conflict", "stale_rv", status(409, "Conflict", "Apply failed with 1 conflict", map[string]any{"reason": "FieldManagerConflict", "field": ".spec"}), false},
		{"internal error", "stale_rv", status(500, "InternalError", modified), false},
		{"policy denial", "recreated", status(403, "Forbidden", "ValidatingAdmissionPolicy 'p' denied request"), false},
		{"unrelated invalid", "recreated", status(422, "Invalid", "spec.template: Invalid value", map[string]any{"reason": "FieldValueInvalid", "field": "spec.template"}), false},
		{"missing", "missing", status(409, "Conflict", "uid mismatch: the provided object specified uid "+uid+", and no existing object was found"), true},
		{"missing, other UID", "missing", status(409, "Conflict", "uid mismatch: the provided object specified uid other, and no existing object was found"), false},
		{"not a Status", "stale_rv", response{code: 409, object: map[string]any{"message": modified}}, false},
		// A-12: a webhook's allowed:false shaped as each accepted refusal.
		{"webhook shaped as stale rv", "stale_rv", status(409, "Conflict", webhook+modified), false},
		{"webhook shaped as missing", "missing", status(409, "Conflict", webhook+"uid mismatch: the provided object specified uid "+uid+", and no existing object was found"), false},
		{"webhook shaped as stale uid", "stale_uid", status(422, "Invalid", webhook+`metadata.uid: Invalid value: "`+uid+`": field is immutable`, uidCause), false},
		{"unknown variant", "fresh", status(409, "Conflict", modified), false},
	}
	for _, c := range cases {
		if err := preconditionRefusal(c.variant, c.r, uid); (err == nil) != c.ok {
			t.Errorf("%s: predicate error %v, want accepted=%v", c.name, err, c.ok)
		}
	}
}

// TestInventoryCompleteness is offline (review AD2-02): readInventory reads the
// six admission collections from a local stand-in server that answers as each
// case says, and inventoryGap must accept only a complete read that holds the
// wanted objects. Failed reads digest to a non-empty, stable value, so a digest
// alone would let them pass. It needs no endpoint and says nothing about a
// live server.
func TestInventoryCompleteness(t *testing.T) {
	// answer supplies the controlled HTTP status and body for one inventory read. The
	// test can independently vary response completeness and the presence of expected
	// objects.
	type answer struct {
		code int
		body string
	}
	object := func(name, uid string) map[string]any {
		return map[string]any{"metadata": map[string]any{"name": name, "uid": uid, "generation": 1}, "spec": map[string]any{"x": name}}
	}
	list := func(objects ...map[string]any) answer {
		data, err := json.Marshal(map[string]any{"items": append([]map[string]any{}, objects...)})
		if err != nil {
			t.Fatal(err)
		}
		return answer{http.StatusOK, string(data)}
	}
	collections := []string{
		"validatingwebhookconfigurations", "mutatingwebhookconfigurations",
		"validatingadmissionpolicies", "validatingadmissionpolicybindings",
		"mutatingadmissionpolicies", "mutatingadmissionpolicybindings",
	}
	forbidden := answer{http.StatusForbidden, `{"kind":"Status","apiVersion":"v1","status":"Failure","reason":"Forbidden","code":403}`}
	wanted := []string{"uid-policy", "uid-binding"}
	cases := []struct {
		name     string
		override map[string]answer
		all      *answer
		want     []string
		ok       bool
	}{
		{"complete with the wanted objects", nil, nil, wanted, true},
		{"every collection forbidden", nil, &forbidden, wanted, false},
		{"every collection forbidden, nothing wanted", nil, &forbidden, nil, false},
		{"one collection forbidden", map[string]answer{"mutatingwebhookconfigurations": forbidden}, nil, wanted, false},
		{"one collection fails with 500", map[string]answer{"mutatingadmissionpolicies": {http.StatusInternalServerError, `{"kind":"Status","code":500}`}}, nil, wanted, false},
		{"unsupported API", map[string]answer{"mutatingadmissionpolicybindings": {http.StatusNotFound, `{"kind":"Status","code":404}`}}, nil, wanted, false},
		{"answer without an items list", map[string]answer{"validatingwebhookconfigurations": {http.StatusOK, `{"kind":"ValidatingWebhookConfigurationList"}`}}, nil, wanted, false},
		{"wanted object missing", map[string]answer{"validatingadmissionpolicybindings": list()}, nil, wanted, false},
		{"empty inventory", map[string]answer{"validatingadmissionpolicies": list(), "validatingadmissionpolicybindings": list()}, nil, nil, false},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			answers := map[string]answer{}
			for _, resource := range collections {
				answers[resource] = list()
			}
			answers["validatingadmissionpolicies"] = list(object("p", "uid-policy"))
			answers["validatingadmissionpolicybindings"] = list(object("p-binding", "uid-binding"))
			for resource, a := range c.override {
				answers[resource] = a
			}
			if c.all != nil {
				for _, resource := range collections {
					answers[resource] = *c.all
				}
			}
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				a, ok := answers[strings.TrimPrefix(r.URL.Path, admissionAPI)]
				if !ok || r.Method != http.MethodGet {
					a = answer{http.StatusNotFound, `{"kind":"Status","code":404}`}
				}
				w.Header().Set("Content-Type", "application/json")
				w.WriteHeader(a.code)
				fmt.Fprint(w, a.body)
			}))
			defer server.Close()
			api := &probeAPI{endpoint: server.URL, client: server.Client()}
			inv := api.readInventory(t, c.name)
			if err := inventoryGap(inv, c.want); (err == nil) != c.ok {
				t.Errorf("inventoryGap error %v, want accepted=%v (digest %s, unread %v)", err, c.ok, inv.digest, inv.unread)
			}
		})
	}
}
