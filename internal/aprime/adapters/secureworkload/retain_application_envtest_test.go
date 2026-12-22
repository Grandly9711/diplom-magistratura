//go:build envtest

package secureworkload

import (
	"crypto/rand"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"sync"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/outcomecrypto"
)

// startApplicationControl observes a single fixture HTTP service on loopback.
// Its client and server have no Kubernetes or database credentials. The caller
// supplies the three lifecycle checkpoints; the offline check assigns each
// completed request to its window using independently recorded timestamps.
func startApplicationControl(t *testing.T, dir string, profile map[string]any) func(string) {
	t.Helper()
	mode := os.Getenv("APRIME_RETAIN_HTTP_CONTROL")
	if mode == "" {
		return func(string) {}
	}
	switch mode {
	case "healthy", "one-503", "one-timeout", "one-wrong-body":
	default:
		t.Fatalf("unknown HTTP control %q", mode)
	}
	const slots = 3
	const deadline = time.Second
	const ready = "application ready\n"
	runID := rand.Text()
	var mu sync.Mutex
	var served []map[string]any
	record := func(row map[string]any) {
		mu.Lock()
		defer mu.Unlock()
		served = append(served, row)
	}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodGet || r.URL.RequestURI() != "/ready" {
			http.NotFound(w, r)
			return
		}
		id := r.Header.Get("X-Request-ID")
		row := map[string]any{"request_id": id, "method": r.Method, "path": r.URL.RequestURI()}
		status, body := http.StatusOK, ready
		if id == runID+"/during/2" {
			switch mode {
			case "one-503":
				status, body = http.StatusServiceUnavailable, "temporarily unavailable\n"
			case "one-wrong-body":
				body = "another fixture response\n"
			case "one-timeout":
				select {
				case <-r.Context().Done():
					row["observation"] = "request_cancelled"
					record(row)
				case <-time.After(2 * deadline):
					t.Error("loopback server did not observe cancellation")
				}
				return
			}
		}
		w.WriteHeader(status)
		if _, err := io.WriteString(w, body); err != nil {
			t.Errorf("fixture HTTP response: %v", err)
		}
		row["status"], row["body_sha256"] = status, outcomecrypto.Digest([]byte(body))
		record(row)
	}))
	t.Cleanup(func() {
		server.Close()
		writeFixtureJSON(t, filepath.Join(dir, "application-server.json"), served)
	})
	client := server.Client()
	client.Timeout = deadline
	client.CheckRedirect = func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }
	url := server.URL + "/ready"
	reg := profile["Registration"].(map[string]any)
	writeFixtureJSON(t, filepath.Join(dir, "application-plan.json"), map[string]any{
		"version": 1, "run_id": runID, "plan_id": reg["PlanID"], "uid": reg["Target"].(map[string]any)["UID"],
		"planned_at": time.Now().UTC(), "url": url, "expected_status": http.StatusOK, "body_sha256": outcomecrypto.Digest([]byte(ready)),
		"requests_per_window": slots, "side_window_ms": 10000, "deadline_ms": deadline.Milliseconds(), "clock_uncertainty_ms": 0,
	})
	file, err := os.OpenFile(filepath.Join(dir, "application-requests.jsonl"), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	must(t, err)
	t.Cleanup(func() { must(t, file.Close()) })
	log := json.NewEncoder(file)
	return func(window string) {
		t.Helper()
		for slot := 1; slot <= slots; slot++ {
			req, err := http.NewRequestWithContext(t.Context(), http.MethodGet, url, nil)
			must(t, err)
			req.Header.Set("X-Request-ID", fmt.Sprintf("%s/%s/%d", runID, window, slot))
			row := map[string]any{"run_id": runID, "window": window, "slot": slot, "method": req.Method, "url": url}
			row["started_at"] = time.Now().UTC()
			resp, err := client.Do(req)
			if err == nil {
				var body []byte
				body, err = io.ReadAll(resp.Body)
				resp.Body.Close()
				if err == nil {
					row["status"], row["body_sha256"] = resp.StatusCode, outcomecrypto.Digest(body)
				}
			}
			row["finished_at"] = time.Now().UTC()
			if err != nil {
				row["error"] = "transport_error"
				if os.IsTimeout(err) {
					row["error"] = "timeout"
				}
			}
			must(t, log.Encode(row))
		}
	}
}
