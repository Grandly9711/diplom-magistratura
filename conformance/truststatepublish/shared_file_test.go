//go:build linux

package truststatepublish_test

import (
	"bytes"
	"encoding/json"
	"io"
	"os"
	"path/filepath"
	"testing"
	"time"

	"pipeline-tool/internal/aprime/adapters/truststatefile"
	pod "pipeline-tool/internal/aprime/application/podoutcome"
	pub "pipeline-tool/internal/aprime/application/truststatepublish"
)

// TestPodPublicationSharedHeadAndWindow uses actual signing and filesystem
// replacement, with a modeled primary clock. An open old reader spans rename.
func TestPodPublicationSharedHeadAndWindow(t *testing.T) {
	f := podFixture(t, pod.AuthorityVersion, pod.AuthorityPayloadType, nil)
	dir, sink := provision(t, initial(f))
	f.p.Sink = sink
	reader, err := truststatefile.Open(dir)
	if err != nil {
		t.Fatal(err)
	}
	before, err := reader.Read(ctx)
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(dir, "head.json")
	old, err := os.Open(path)
	if err != nil {
		t.Fatal(err)
	}
	defer old.Close()
	oldInfo, err := old.Stat()
	if err != nil {
		t.Fatal(err)
	}
	event := eventOf(f.l.v)
	f.l.v.DatabaseNow = event.IssuedAt.Add(29 * time.Second)
	s, err := pub.NewPod(f.p, f.c)
	if err != nil {
		t.Fatal(err)
	}
	published, err := s.PublishEvent(ctx, event)
	if err != nil || !event.Matches(published) {
		t.Fatalf("late publication lost the original event: %v", err)
	}
	current, err := reader.Read(ctx)
	want, encodeErr := json.Marshal(published)
	if err != nil || encodeErr != nil || !bytes.Equal(current, want) || bytes.Equal(before, current) {
		t.Fatalf("existing feed reader did not see the exact new publication: %v %v", err, encodeErr)
	}
	oldBytes, err := io.ReadAll(old)
	newInfo, statErr := os.Stat(path)
	if err != nil || statErr != nil || !bytes.Equal(oldBytes, before) || os.SameFile(oldInfo, newInfo) {
		t.Fatalf("reader spanning install saw changed bytes or in-place write: %v %v", err, statErr)
	}

	anchor := published.Anchor
	anchor.RootPublicKey = f.c.Anchor.RootPublicKey
	signed, err := f.p.States.VerifyState(ctx, published.Envelope, anchor)
	if err != nil || !signed.IssuedAt.Equal(event.IssuedAt) || !signed.NotBefore.Equal(event.IssuedAt) ||
		!signed.NotAfter.Equal(event.NotAfter) || signed.NotAfter.Sub(signed.IssuedAt) != 30*time.Second {
		t.Fatalf("installed bytes changed the signed 30-second window: %v", err)
	}
	f.l.v.DatabaseNow = event.NotAfter.Add(-time.Nanosecond)
	replayed, err := s.PublishEvent(ctx, event)
	sameInfo, statErr := os.Stat(path)
	replayBytes, readErr := reader.Read(ctx)
	if err != nil || statErr != nil || readErr != nil || f.sign.calls != 1 ||
		!bytes.Equal(replayed.Envelope, published.Envelope) || !bytes.Equal(replayBytes, want) ||
		!os.SameFile(newInfo, sameInfo) {
		t.Fatalf("exact replay changed the signed bytes or inode: %v %v %v", err, statErr, readErr)
	}
	f.l.v.DatabaseNow = event.NotAfter
	if p, err := s.PublishEvent(ctx, event); err == nil || len(p.Envelope) != 0 {
		t.Fatal("publisher accepted the exclusive expiry boundary")
	}
	stored, err := reader.Read(ctx)
	if err != nil || !bytes.Equal(stored, want) || f.sign.calls != 1 {
		t.Fatalf("expiry changed the stored historical bytes: %v", err)
	}
}
