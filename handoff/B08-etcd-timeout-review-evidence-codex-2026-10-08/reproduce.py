#!/usr/bin/env python3
"""Exercise the peer's actual decoder through a read-only Go overlay.

The added test reconstructs the current whitelist expression and demonstrates
the proposed strict Status predicate. Its injected RoundTripper has no socket,
cluster or server; this is parser/branch evidence, never live conformance proof.
"""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path.cwd()
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / "conformance/b08ext/api_test.go"
REVIEWED = [SOURCE, ROOT / "conformance/b08ext/ambiguity_test.go"]

TEST = r'''
// reviewTimeoutTransport supplies one recorded body without contacting a server.
type reviewTimeoutTransport struct { body string }
func (r reviewTimeoutTransport) RoundTrip(*http.Request) (*http.Response, error) {
    return &http.Response{StatusCode: 500, Header: http.Header{"Content-Type": {"application/json"}},
        Body: io.NopCloser(strings.NewReader(r.body))}, nil
}

func reviewDecoded(t *testing.T, body string) response {
    t.Helper()
    api := &probeAPI{endpoint: "http://127.0.0.1:1", client: &http.Client{Transport: reviewTimeoutTransport{body: body}}}
    r, err := api.send(http.MethodPatch, "/recorded-response", "application/json", nil)
    if err != nil { t.Fatal(err) }
    return r
}

// reviewStrictEtcdTimeout is a proposed predicate in an overlay-only fixture.
// Its match preserves uncertainty and does not assert response origin or NO_EFFECT.
func reviewStrictEtcdTimeout(r response) bool {
    reason, present := r.object["reason"]
    if present && reason != "" { return false }
    return r.code == 500 && r.object["kind"] == "Status" && r.object["apiVersion"] == "v1" &&
        r.object["status"] == "Failure" && r.object["code"] == json.Number("500") &&
        r.object["message"] == "etcdserver: request timed out"
}

const reviewRecordedBody = `{"kind":"Status","apiVersion":"v1","metadata":{},"status":"Failure","message":"etcdserver: request timed out","code":500}`

func TestReviewEtcdTimeoutRejectedByCurrentWhitelist(t *testing.T) {
    r := reviewDecoded(t, reviewRecordedBody)
    reason, _ := statusReason(r.object)
    // Exact current typed-response gate: send returned nil error, so bUntyped=false.
    accepted := r.code == http.StatusOK || r.code == http.StatusGatewayTimeout && reason == "Timeout"
    if accepted || !reviewStrictEtcdTimeout(r) { t.Fatal("recorded Status does not expose the expected whitelist gap") }
    t.Log("recorded JSON decoded successfully; existing typed whitelist rejects it; strict draft recognizes UNKNOWN candidate")
    for _, body := range []string{
        strings.Replace(reviewRecordedBody, `"code":500`, `"reason":0,"code":500`, 1),
        strings.Replace(reviewRecordedBody, `"code":500`, `"reason":null,"code":500`, 1),
        strings.Replace(reviewRecordedBody, `"code":500`, `"reason":"InternalError","code":500`, 1),
        strings.Replace(reviewRecordedBody, `"code":500`, `"code":504`, 1),
        strings.Replace(reviewRecordedBody, `"kind":"Status"`, `"kind":"Deployment"`, 1),
        strings.Replace(reviewRecordedBody, `"status":"Failure"`, `"status":"Success"`, 1),
        strings.Replace(reviewRecordedBody, `"apiVersion":"v1"`, `"apiVersion":"v2"`, 1),
        strings.Replace(reviewRecordedBody, `etcdserver: request timed out`, `etcdserver: request timed out later`, 1),
    } {
        if reviewStrictEtcdTimeout(reviewDecoded(t, body)) { t.Fatalf("strict draft accepted malformed/foreign Status: %s", body) }
    }
    emptyReason := strings.Replace(reviewRecordedBody, `"code":500`, `"reason":"","code":500`, 1)
    if !reviewStrictEtcdTimeout(reviewDecoded(t, emptyReason)) { t.Fatal("explicit empty-string reason should be accepted") }
}

func TestReviewReasonHelperCannotProveEmptyString(t *testing.T) {
    malformed := strings.Replace(reviewRecordedBody, `"code":500`, `"reason":0,"code":500`, 1)
    r := reviewDecoded(t, malformed)
    reason, _ := statusReason(r.object)
    if reason != "" || reviewStrictEtcdTimeout(r) { t.Fatal("reason coercion hazard was not reproduced") }
    t.Log("statusReason returns an empty string for reason:0; direct shape checking rejects it")
}
'''


def hashes():
    return {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in REVIEWED}


before = hashes()
with tempfile.TemporaryDirectory(prefix="codex-etcd-timeout-review-") as temporary:
    folder = Path(temporary)
    altered = folder / "api_test.go"
    altered.write_text(SOURCE.read_text() + TEST)
    overlay = folder / "overlay.json"
    overlay.write_text(json.dumps({"Replace": {str(SOURCE): str(altered)}}))
    command = ["go", "test", "-buildvcs=false", "-race", "-tags=b08", "-count=1", "-v",
               "-overlay=" + str(overlay), "-run=^TestReview", "./conformance/b08ext"]
    result = subprocess.run(command, cwd=ROOT, env=dict(os.environ, GOCACHE="/tmp/diplom-resume-go-cache"),
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    (OUT / "reproduction.txt").write_text(result.stdout)
after = hashes()
(OUT / "result.json").write_text(json.dumps({"command": command, "exit_code": result.returncode,
    "sources_before": before, "sources_after": after, "unchanged": before == after,
    "limitations": "Overlay-only decoder and branch fixtures; no live server or proposed peer fix applied."}, indent=2) + "\n")
print(result.stdout)
raise SystemExit(0 if result.returncode == 0 and before == after else 1)
