package main

import (
	"bytes"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// TestStore exercises a detached key, stale concurrent proposals and record edits.
func TestStore(t *testing.T) {
	d := t.TempDir()
	var pub, out bytes.Buffer
	if run("init", d, nil, &pub) != nil || run("init", d, nil, &pub) == nil {
		t.Fatal("bootstrap")
	}
	key := filepath.Join(t.TempDir(), "pub")
	if os.WriteFile(key, pub.Bytes(), 0600) != nil {
		t.Fatal("public key")
	}
	p := proposal{point{2, strings.Repeat("a", 64)}, zero()}
	data, _ := json.Marshal(p)
	if run("put", d, bytes.NewReader(data), &out) != nil || run("verify", key, bytes.NewReader(out.Bytes()), &bytes.Buffer{}) != nil {
		t.Fatal("receipt")
	}
	if run("put", d, bytes.NewReader(data), &out) == nil {
		t.Fatal("replay")
	}
	bad := bytes.Replace(out.Bytes(), []byte("aaaa"), []byte("bbbb"), 1)
	if run("verify", key, bytes.NewReader(bad), &out) == nil {
		t.Fatal("tampering")
	}
}

// TestHistory ensures later receipts depend on all earlier stored signatures.
func TestHistory(t *testing.T) {
	d := t.TempDir()
	var out bytes.Buffer
	if err := run("init", d, nil, &out); err != nil {
		t.Fatal(err)
	}
	prev := zero()
	for _, p := range []point{{1, strings.Repeat("a", 64)}, {4, strings.Repeat("b", 64)}} {
		data, _ := json.Marshal(proposal{p, prev})
		out.Reset()
		if err := run("put", d, bytes.NewReader(data), &out); err != nil {
			t.Fatal(err)
		}
		prev = p
	}
	var last bytes.Buffer
	if run("latest", d, nil, &last) != nil || !bytes.Equal(out.Bytes(), last.Bytes()) {
		t.Fatal("latest")
	}
	path := filepath.Join(d, "00000000000000000001.json")
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, bytes.Replace(b, []byte("aaaa"), []byte("bbbb"), 1), 0600); err != nil {
		t.Fatal(err)
	}
	if run("latest", d, nil, &out) == nil {
		t.Fatal("accepted corrupted predecessor")
	}
}
