//go:build envtest

package secureworkload

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"hash"
	"io"
	"os"
	"path/filepath"
	"testing"
	"time"
)

// firstReceiptOutput timestamps the first complete stdout line as the fixture
// receives it from the child. The original bytes, including later lines, go
// to the process journal. Cmd.Wait joins the writer before its fields are read.
type firstReceiptOutput struct {
	raw      io.Writer
	lineHash hash.Hash
	received time.Time
}

func (w *firstReceiptOutput) Write(p []byte) (int, error) {
	if w.received.IsZero() {
		part := p
		if i := bytes.IndexByte(p, '\n'); i >= 0 {
			w.received = time.Now().UTC()
			part = p[:i+1]
		}
		_, _ = w.lineHash.Write(part)
	}
	return w.raw.Write(p)
}

// startTimedRetainRestart owns the returning process's stdout pipe and file.
// Its finish function waits for the child and for os/exec to drain the pipe.
func startTimedRetainRestart(t *testing.T, dir string) (*retainProcess, func()) {
	t.Helper()
	log, err := os.OpenFile(filepath.Join(dir, "restarted.jsonl"), os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	must(t, err)
	t.Cleanup(func() { must(t, log.Close()) })
	output := &firstReceiptOutput{raw: log, lineHash: sha256.New()}
	process := launchRetainProcess(t, dir, "restarted", "profile.json", output)
	return process, func() {
		t.Helper()
		process.stop(t, false)
		if output.received.IsZero() {
			t.Fatal("returning process emitted no complete stdout line")
		}
		writeFixtureJSON(t, filepath.Join(dir, "restart-stdout.json"), map[string]any{
			"pid":         process.PID,
			"received_at": output.received,
			"line_sha256": "sha256:" + hex.EncodeToString(output.lineHash.Sum(nil)),
		})
	}
}

func TestRetainStdoutFirstCompleteLine(t *testing.T) {
	var journal bytes.Buffer
	w := firstReceiptOutput{raw: &journal, lineHash: sha256.New()}
	_, err := io.WriteString(&w, "first")
	must(t, err)
	if !w.received.IsZero() {
		t.Fatal("partial stdout line recorded as complete")
	}
	_, err = io.WriteString(&w, "\nsecond\n")
	must(t, err)
	at := w.received
	_, err = io.WriteString(&w, "third\n")
	must(t, err)
	want := sha256.Sum256([]byte("first\n"))
	if at.IsZero() || w.received != at || !bytes.Equal(w.lineHash.Sum(nil), want[:]) ||
		journal.String() != "first\nsecond\nthird\n" {
		t.Fatal("first stdout timestamp, line digest or preserved journal differs")
	}
}
